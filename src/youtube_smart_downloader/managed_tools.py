"""Releases of the external tools downloaded from GitHub on request, and changes of source."""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import IO

from .tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    STAGING_PREFIX,
    YT_DLP_DISTRIBUTION,
    Channel,
    Distribution,
    ManagedCopy,
    Source,
    file_sha256,
)
from .tools import Recovery, ToolManager, ToolSpec, ToolStatus, windows_supported

REPOSITORIES: dict[Channel, str] = {
    "stable": "yt-dlp/yt-dlp",
    "nightly": "yt-dlp/yt-dlp-nightly-builds",
}
GITHUB = "https://github.com"
# GitHub redirects the files of a release to the second origin.
ALLOWED_ORIGINS = frozenset({GITHUB, "https://release-assets.githubusercontent.com"})

CHECKSUMS_LIMIT_BYTES = 64 * 1024
# Far above the current sizes, which are 95 MB to download and 200 MB unpacked for FFmpeg.
DOWNLOAD_LIMIT_BYTES = 300 * 1024 * 1024
UNPACKED_LIMIT_BYTES = 800 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
CONNECTION_TIMEOUT_SECONDS = 15.0
DOWNLOAD_TIMEOUT_SECONDS = 15 * 60.0
# The first run of a new executable can wait for the antivirus.
FIRST_RUN_TIMEOUT_SECONDS = 60.0

# Files that are extracted, by their full name in the archive. ffplay is left out, because the
# application does not use it.
ARCHIVE_FILES = {
    DENO_DISTRIBUTION: re.compile(r"deno\.exe"),
    FFMPEG_DISTRIBUTION: re.compile(
        r"[^/]+/(?:bin/(?:ffmpeg\.exe|ffprobe\.exe|[a-z]+-[0-9]+\.dll)|LICENSE\.txt)"
    ),
}


class ManagedError(RuntimeError):
    """An explained failure that leaves the active tool as it was."""


@dataclass(frozen=True)
class Release:
    """A release that can be downloaded."""

    channel: Channel
    # What the main program reports; for FFmpeg, without the build date that follows it.
    version: str
    distribution: Distribution = YT_DLP_DISTRIBUTION
    # Tag of an FFmpeg build, which does not contain the version.
    build_tag: str = ""

    @property
    def repository(self) -> str:
        """GitHub repository that publishes the release."""
        if self.distribution is DENO_DISTRIBUTION:
            return "denoland/deno"
        if self.distribution is FFMPEG_DISTRIBUTION:
            return "BtbN/FFmpeg-Builds"
        return REPOSITORIES[self.channel]

    @property
    def tag(self) -> str:
        """Tag of the release on GitHub."""
        if self.distribution is DENO_DISTRIBUTION:
            return f"v{self.version}"
        return self.build_tag or self.version

    @property
    def file(self) -> str:
        """Name of the file to download: a program or an archive."""
        if self.distribution is DENO_DISTRIBUTION:
            return "deno-x86_64-pc-windows-msvc.zip"
        if self.distribution is FFMPEG_DISTRIBUTION:
            branch = ".".join(self.version.removeprefix("n").split("-")[0].split(".")[:2])
            return f"ffmpeg-{self.version}-win64-gpl-shared-{branch}.zip"
        return "yt-dlp.exe"

    @property
    def checksums(self) -> str:
        """Name of the file with the published checksum."""
        if self.distribution is DENO_DISTRIBUTION:
            return self.file + ".sha256sum"
        if self.distribution is FFMPEG_DISTRIBUTION:
            return "checksums.sha256"
        return "SHA2-256SUMS"

    @property
    def title(self) -> str:
        """Name and version for messages."""
        return f"{self.distribution.label} {self.version.removeprefix('n')}"

    def reported_by(self, version: str) -> bool:
        """Check whether the version reported by a program belongs to this release."""
        if self.distribution is FFMPEG_DISTRIBUTION:
            return re.fullmatch(re.escape(self.version) + r"(?:-[0-9]{8})?", version) is not None
        return version == self.version


def published_sha256(text: str, name: str) -> list[str]:
    """Return the checksums listed for a file.

    Most projects publish lines with the checksum and the name. Deno publishes the output of
    PowerShell for its Windows files: one field per line, with the path of its build machine.
    """
    lines = [line.split() for line in text.splitlines()]
    found = [line[0] for line in lines if len(line) == 2 and line[1] == name]
    fields = dict(re.findall(r"^(Algorithm|Hash|Path)\s*:\s*(.+?)\s*$", text, re.M))
    if (
        fields.keys() == {"Algorithm", "Hash", "Path"}
        and fields["Algorithm"] == "SHA256"
        and PureWindowsPath(fields["Path"]).name == name
    ):
        found.append(fields["Hash"])
    return [value.lower() for value in found if re.fullmatch(r"[0-9A-Fa-f]{64}", value)]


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
        if not YT_DLP_DISTRIBUTION.version.fullmatch(version):
            raise ManagedError("GitHub did not return a recognized yt-dlp release")
        return Release(channel, version)

    def expected_sha256(self, release: Release) -> str:
        """Return the checksum published for the file of this release."""
        data = b"".join(self.read(release, release.checksums, CHECKSUMS_LIMIT_BYTES))
        found = published_sha256(data.decode("utf-8", errors="replace"), release.file)
        if len(found) != 1:
            raise ManagedError(
                f"The release does not include a valid checksum for {release.distribution.label}"
            )
        return found[0]

    def read(
        self,
        release: Release,
        name: str,
        limit_bytes: int,
        progress: Callable[[int], None] = lambda _percentage: None,
    ) -> Iterator[bytes]:
        """Yield a file of the release, rejecting it if it is too large or incomplete."""
        url = f"{self.base}/{release.repository}/releases/download/{release.tag}/{name}"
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


def extract(archive: Path, distribution: Distribution, folder: Path) -> None:
    """Unpack the needed files of a verified archive, without its folders.

    Nothing is written with a name taken from the archive unless it matches the expected ones.
    """
    label = distribution.label
    try:
        with zipfile.ZipFile(archive) as content:
            wanted: dict[str, zipfile.ZipInfo] = {}
            for entry in content.infolist():
                path = PureWindowsPath(entry.filename)
                if path.anchor or ".." in path.parts:
                    raise ManagedError(f"The {label} archive contains an unsafe path")
                if ARCHIVE_FILES[distribution].fullmatch(entry.filename) is None:
                    continue
                if path.name in wanted:
                    raise ManagedError(f"The {label} archive contains a repeated file")
                wanted[path.name] = entry
            if not set(distribution.executables) <= wanted.keys():
                raise ManagedError(f"The {label} archive does not contain the expected files")
            # zipfile never writes more than the size declared for each entry.
            if sum(entry.file_size for entry in wanted.values()) > UNPACKED_LIMIT_BYTES:
                raise ManagedError(f"The {label} archive is larger than expected")
            for name, entry in wanted.items():
                with content.open(entry) as source, (folder / name).open("xb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as exc:
        if isinstance(exc, ManagedError):
            raise
        raise ManagedError(f"The {label} archive cannot be read") from exc


class ManagedTool:
    """Change the source of a tool; every operation checks the new one before using it."""

    def __init__(
        self,
        manager: ToolManager,
        client: ReleaseClient | None = None,
        distribution: Distribution = YT_DLP_DISTRIBUTION,
    ) -> None:
        self.manager = manager
        self.distribution = distribution
        self.store = manager.store(distribution)
        self.client = client or ReleaseClient(manager.runner.check_cancelled)

    def install(self, release: Release, log: Callable[[str], None]) -> ToolStatus:
        """Download, verify and activate a confirmed release.

        A copy that is already stored and intact is used without downloading it again.
        """
        label = self.distribution.label
        if release.distribution is not self.distribution:
            raise ValueError("The release belongs to another tool")
        if not self.distribution.version.fullmatch(release.version):
            raise ManagedError(f"That {label} version is not recognized")
        if not windows_supported():
            raise ManagedError(f"The app can only download {label} on Windows")
        source = Source("managed", release.channel, release.version)
        stored = self._check(source)
        if all(status.usable for status in stored):
            return self._activate(stored[0])
        try:
            copy = self._download(release, log)
        except OSError as exc:
            raise ManagedError(f"Could not save {label} ({exc.strerror})") from exc
        spec = stored[0].spec
        path = str(self.store.path(source))
        status = ToolStatus(spec, path=path, version=copy.version, source=source)
        return self._activate(status, copy)

    def _download(self, release: Release, log: Callable[[str], None]) -> ManagedCopy:
        """Store a release that matches its checksum and whose programs report its version."""
        expected = self.client.expected_sha256(release)
        self.store.folder.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=STAGING_PREFIX, dir=self.store.folder)
        staged = Path(name)
        reported = 0

        def progress(percentage: int) -> None:
            nonlocal reported
            if percentage >= reported + 25:
                reported = percentage - percentage % 25
                log(f"Downloading {release.title}: {reported}%")

        try:
            log(f"Downloading {release.title}...")
            digest = hashlib.sha256()
            with os.fdopen(descriptor, "wb") as stream:
                for chunk in self.client.read(
                    release, release.file, DOWNLOAD_LIMIT_BYTES, progress
                ):
                    digest.update(chunk)
                    stream.write(chunk)
            log("Checking the downloaded file...")
            if digest.hexdigest() != expected:
                raise ManagedError(
                    f"The downloaded {self.distribution.label} does not match its published "
                    "checksum"
                )
            return self._store(release, staged)
        finally:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass  # It is never used, and the next activation deletes it.

    def _store(self, release: Release, staged: Path) -> ManagedCopy:
        """Put the files of a verified download in their folder and run them once.

        The folder is not used until the state names it, so a failure leaves the active copy
        as it was. A damaged copy of the same release is replaced.
        """
        folder = self.store.copy_folder(Source("managed", release.channel, release.version))
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        try:
            if self.distribution in ARCHIVE_FILES:
                extract(staged, self.distribution, folder)
            else:
                staged.replace(folder / self.distribution.executables[0])
            files = tuple((p.name, file_sha256(p)) for p in sorted(folder.iterdir()))
            for spec, executable in self.manager.programs(self.distribution):
                self._check_first_run(release, spec, str(folder / executable))
            return ManagedCopy(release.channel, release.version, files)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def _check_first_run(self, release: Release, spec: ToolSpec, path: str) -> None:
        try:
            version = self.manager.version(spec, path, FIRST_RUN_TIMEOUT_SECONDS)
        except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
            raise ManagedError(
                f"The downloaded {spec.name} does not work on this computer"
            ) from exc
        if not release.reported_by(version):
            raise ManagedError(f"The downloaded {spec.name} reports a different version")

    def go_back(self) -> ToolStatus:
        """Activate the previous source; the replaced one can be restored the same way."""
        previous = self.store.load().previous
        if previous is None:
            raise ManagedError("There is no previous source to go back to")
        return self._activate_checked(previous)

    def use_winget(self) -> ToolStatus:
        """Activate the installed winget copy of yt-dlp, whatever its version."""
        return self._activate_checked(Source("winget"))

    def _check(self, source: Source) -> list[ToolStatus]:
        return self.manager.check_distribution(self.distribution, self.store.load(), source)

    def _activate_checked(self, source: Source) -> ToolStatus:
        statuses = self._check(source)
        failed = next((status for status in statuses if not status.usable), None)
        if failed is not None:
            raise ManagedError(
                f"That {failed.spec.name} cannot be used, so nothing changed. {failed.error}"
            )
        return self._activate(statuses[0])

    def _activate(self, status: ToolStatus, copy: ManagedCopy | None = None) -> ToolStatus:
        """Choose a source that has just been checked, as a single replacement of the state."""
        current = self._check(self.store.load().chosen)
        self.manager.runner.check_cancelled()
        damaged = any(status.damaged for status in current)
        try:
            self.store.activate(status.source, copy=copy, keep_current=not damaged)
        except OSError as exc:
            raise ManagedError(
                f"Could not save the chosen {self.distribution.label} ({exc.strerror})"
            ) from exc
        return status


def recovery_options(manager: ToolManager, status: ToolStatus) -> Recovery:
    """Find the working alternatives to a damaged yt-dlp, with their real versions.

    Args:
        manager: Runs the checks.
        status: The damaged yt-dlp, with the versions of its other copies.
    """
    winget = next((c for c in status.other_copies if c.origin == "winget" and c.version), None)
    state = manager.store(YT_DLP_DISTRIBUTION).load()
    previous = None
    if state.previous is not None:
        found = manager.check_distribution(YT_DLP_DISTRIBUTION, state, state.previous)[0]
        # The first copy in PATH can be the winget one, which is already offered.
        if found.usable and not (winget and os.path.samefile(found.path, winget.path)):
            previous = found
    return Recovery(winget, previous)
