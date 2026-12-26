"""Official yt-dlp releases downloaded from GitHub on request, and changes of source."""

from __future__ import annotations

import http.client
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from .tools import YT_DLP, Recovery, ToolManager, ToolStatus, windows_supported
from .yt_dlp_source import (
    EXECUTABLE,
    STAGING_PREFIX,
    VERSION,
    Channel,
    ManagedCopy,
    Source,
    file_sha256,
)

REPOSITORIES: dict[Channel, str] = {
    "stable": "yt-dlp/yt-dlp",
    "nightly": "yt-dlp/yt-dlp-nightly-builds",
}
GITHUB = "https://github.com"
# GitHub redirects the files of a release to the second origin.
ALLOWED_ORIGINS = frozenset({GITHUB, "https://release-assets.githubusercontent.com"})

CHECKSUMS = "SHA2-256SUMS"
CHECKSUMS_LIMIT_BYTES = 64 * 1024
EXECUTABLE_LIMIT_BYTES = 100 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
CONNECTION_TIMEOUT_SECONDS = 15.0
DOWNLOAD_TIMEOUT_SECONDS = 15 * 60.0
# The first run of a new executable can wait for the antivirus.
FIRST_RUN_TIMEOUT_SECONDS = 60.0


class ManagedError(RuntimeError):
    """An explained failure that leaves the active yt-dlp as it was."""


@dataclass(frozen=True)
class Release:
    """An official release; its tag is the version that yt-dlp reports."""

    channel: Channel
    version: str

    @property
    def repository(self) -> str:
        """GitHub repository that publishes the channel."""
        return REPOSITORIES[self.channel]


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Reject a redirect before connecting to an origin that is not allowed."""

    def __init__(self, origins: frozenset[str]) -> None:
        self.origins = origins

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        parts = urllib.parse.urlsplit(newurl)
        if f"{parts.scheme}://{parts.netloc}" not in self.origins:
            raise ManagedError("GitHub redirected the request to an unexpected address")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class ReleaseClient:
    """Read official releases; the origins only change to test against a local server."""

    def __init__(
        self,
        check_cancelled: Callable[[], None],
        *,
        base: str = GITHUB,
        origins: frozenset[str] = ALLOWED_ORIGINS,
    ) -> None:
        self.check_cancelled = check_cancelled
        self.base = base
        self.opener = urllib.request.build_opener(_CheckedRedirects(origins))

    def latest(self, channel: Channel) -> Release:
        """Resolve the latest release from the redirect of its page, without the API."""
        page = f"{self.base}/{REPOSITORIES[channel]}/releases"
        self.check_cancelled()
        try:
            with self.opener.open(page + "/latest", timeout=CONNECTION_TIMEOUT_SECONDS) as response:
                address = response.geturl()
        except (OSError, http.client.HTTPException) as exc:
            raise _network_error(exc) from exc
        self.check_cancelled()
        version = address.removeprefix(page + "/tag/")
        if not VERSION.fullmatch(version):
            raise ManagedError("GitHub did not return a recognized yt-dlp release")
        return Release(channel, version)

    def expected_sha256(self, release: Release) -> str:
        """Return the checksum published for the executable of this release."""
        data = b"".join(self.read(release, CHECKSUMS, CHECKSUMS_LIMIT_BYTES))
        lines = [line.split() for line in data.decode("utf-8", errors="replace").splitlines()]
        found = [line[0].lower() for line in lines if len(line) == 2 and line[1] == EXECUTABLE]
        if len(found) != 1 or len(found[0]) != 64:
            raise ManagedError("The release does not include a valid checksum for yt-dlp")
        return found[0]

    def read(
        self,
        release: Release,
        name: str,
        limit_bytes: int,
        progress: Callable[[int], None] = lambda _percentage: None,
    ) -> Iterator[bytes]:
        """Yield a file of the release, rejecting it if it is too large or incomplete."""
        url = f"{self.base}/{release.repository}/releases/download/{release.version}/{name}"
        deadline = time.monotonic() + DOWNLOAD_TIMEOUT_SECONDS
        self.check_cancelled()
        try:
            with self.opener.open(url, timeout=CONNECTION_TIMEOUT_SECONDS) as response:
                length = response.headers.get("Content-Length", "")
                expected = int(length) if length.isdecimal() else None
                received = 0
                # read1 returns what has arrived, so a slow server cannot delay cancellation.
                while chunk := response.read1(CHUNK_BYTES):
                    self.check_cancelled()
                    received += len(chunk)
                    if received > limit_bytes:
                        raise ManagedError("The downloaded file is larger than expected")
                    if time.monotonic() > deadline:
                        raise ManagedError("The download took too long")
                    if expected:
                        progress(min(100, received * 100 // expected))
                    yield chunk
                if expected is not None and received != expected:
                    raise ManagedError("The download was interrupted before it finished")
        except (OSError, http.client.HTTPException) as exc:
            raise _network_error(exc) from exc


def _network_error(exc: Exception) -> ManagedError:
    """Explain a connection failure without addresses, which can be signed."""
    if isinstance(exc, urllib.error.HTTPError):
        reason = f"HTTP {exc.code}"
        if exc.code in (403, 429):
            reason += ", it may be limiting requests; try again later"
    else:
        cause = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        reason = type(cause).__name__ if isinstance(cause, Exception) else "no connection"
    return ManagedError(f"Could not download from GitHub ({reason})")


class ManagedYtDlp:
    """Change the source of yt-dlp; every operation checks the new one before using it."""

    def __init__(self, manager: ToolManager, client: ReleaseClient | None = None) -> None:
        self.manager = manager
        self.store = manager.store
        self.client = client or ReleaseClient(manager.runner.check_cancelled)

    def install(self, release: Release, log: Callable[[str], None]) -> ToolStatus:
        """Download, verify and activate a confirmed release.

        A copy that is already stored and intact is used without downloading it again.
        """
        if not windows_supported():
            raise ManagedError("The app can only download yt-dlp on Windows")
        source = Source("managed", release.channel, release.version)
        stored = self.manager.check_yt_dlp(self.store.load(), source)
        if stored.usable:
            return self._activate(stored)
        try:
            copy = self._download(release, log)
        except OSError as exc:
            raise ManagedError(f"Could not save yt-dlp ({exc.strerror})") from exc
        path = str(self.store.path(source))
        status = ToolStatus(YT_DLP, path=path, version=copy.version, source=source)
        return self._activate(status, copy)

    def _download(self, release: Release, log: Callable[[str], None]) -> ManagedCopy:
        """Store a release that matches its checksum and reports its version."""
        expected = self.client.expected_sha256(release)
        self.store.folder.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(
            prefix=STAGING_PREFIX, suffix=".exe", dir=self.store.folder
        )
        staged = Path(name)
        reported = 0

        def progress(percentage: int) -> None:
            nonlocal reported
            if percentage >= reported + 25:
                reported = percentage - percentage % 25
                log(f"Downloading yt-dlp {release.version}: {reported}%")

        try:
            log(f"Downloading yt-dlp {release.version}...")
            with os.fdopen(descriptor, "wb") as stream:
                for chunk in self.client.read(
                    release, EXECUTABLE, EXECUTABLE_LIMIT_BYTES, progress
                ):
                    stream.write(chunk)
            log("Checking the downloaded file...")
            if file_sha256(staged) != expected:
                raise ManagedError("The downloaded yt-dlp does not match its published checksum")
            try:
                version = self.manager.version(YT_DLP, name, FIRST_RUN_TIMEOUT_SECONDS)
            except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
                raise ManagedError("The downloaded yt-dlp does not work on this computer") from exc
            if version != release.version:
                raise ManagedError("The downloaded yt-dlp reports a different version")
            copy = ManagedCopy(release.channel, release.version, expected)
            destination = self.store.path(copy.source)
            destination.parent.mkdir(exist_ok=True)
            staged.replace(destination)
            return copy
        finally:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass  # It is never used, and the next activation deletes it.

    def go_back(self) -> ToolStatus:
        """Activate the previous source; the replaced one can be restored the same way."""
        previous = self.store.load().previous
        if previous is None:
            raise ManagedError("There is no previous yt-dlp to go back to")
        return self._activate_checked(previous)

    def use_winget(self) -> ToolStatus:
        """Activate the installed winget copy, whatever its version."""
        return self._activate_checked(Source("winget"))

    def _activate_checked(self, source: Source) -> ToolStatus:
        status = self.manager.check_yt_dlp(self.store.load(), source)
        if not status.usable:
            raise ManagedError(f"That yt-dlp cannot be used, so nothing changed. {status.error}")
        return self._activate(status)

    def _activate(self, status: ToolStatus, copy: ManagedCopy | None = None) -> ToolStatus:
        """Choose a source that has just been checked, as a single replacement of the state."""
        state = self.store.load()
        current = self.manager.check_yt_dlp(state, state.chosen)
        self.manager.runner.check_cancelled()
        try:
            self.store.activate(status.source, copy=copy, keep_current=not current.damaged)
        except OSError as exc:
            raise ManagedError(f"Could not save the chosen yt-dlp ({exc.strerror})") from exc
        return status


def recovery_options(manager: ToolManager, status: ToolStatus) -> Recovery:
    """Find the working alternatives to a damaged copy, with their real versions.

    Args:
        manager: Runs the checks.
        status: The damaged yt-dlp, with the versions of its other copies.
    """
    winget = next((c for c in status.other_copies if c.origin == "winget" and c.version), None)
    state = manager.store.load()
    previous = None
    if state.previous is not None:
        found = manager.check_yt_dlp(state, state.previous)
        # The first copy in PATH can be the winget one, which is already offered.
        if found.usable and not (winget and os.path.samefile(found.path, winget.path)):
            previous = found
    return Recovery(winget, previous)
