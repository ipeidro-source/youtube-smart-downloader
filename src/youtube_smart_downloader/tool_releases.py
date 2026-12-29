"""Releases on GitHub of the external tools and of this application, with their checksums."""

from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path, PureWindowsPath
from typing import IO, Any

from . import APP_NAME, PROJECT_URL
from .settings import config_file
from .storage import atomic_text
from .tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Channel,
    Distribution,
)

REPOSITORIES: dict[Channel, str] = {
    "stable": "yt-dlp/yt-dlp",
    "nightly": "yt-dlp/yt-dlp-nightly-builds",
}
# Not one of the tools: it is only discovered and downloaded with the same rules.
APPLICATION_DISTRIBUTION = Distribution(
    "application",
    APP_NAME,
    re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"),
    ("YouTubeSmartDownloader.exe",),
)
GITHUB = "https://github.com"
GITHUB_API = "https://api.github.com"
# GitHub redirects the files of a release to the last origin.
ALLOWED_ORIGINS = frozenset({GITHUB, GITHUB_API, "https://release-assets.githubusercontent.com"})

# Gives time to find and withdraw a malicious or broken release before it is offered.
WAITING_PERIOD = timedelta(days=3)
CACHE_SECONDS = 6 * 60 * 60
# FFmpeg and nightly yt-dlp can publish every day, so this covers the waiting period.
RELEASES_PER_QUERY = 10
QUERY_LIMIT_BYTES = 16 * 1024 * 1024
CHECKSUMS_LIMIT_BYTES = 64 * 1024
# Far above the current sizes; the largest one is FFmpeg, with 95 MB.
DOWNLOAD_LIMIT_BYTES = 300 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
CONNECTION_TIMEOUT_SECONDS = 15.0
DOWNLOAD_TIMEOUT_SECONDS = 15 * 60.0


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
    # Not part of its identity: a release named without asking GitHub does not have them.
    published: datetime | None = field(default=None, compare=False)
    size: int = field(default=0, compare=False)

    @property
    def repository(self) -> str:
        """GitHub repository that publishes the release."""
        if self.distribution is DENO_DISTRIBUTION:
            return "denoland/deno"
        if self.distribution is FFMPEG_DISTRIBUTION:
            return "BtbN/FFmpeg-Builds"
        if self.distribution is APPLICATION_DISTRIBUTION:
            return PROJECT_URL.removeprefix(f"{GITHUB}/")
        return REPOSITORIES[self.channel]

    @property
    def tag(self) -> str:
        """Tag of the release on GitHub."""
        if self.distribution in (DENO_DISTRIBUTION, APPLICATION_DISTRIBUTION):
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
        return self.distribution.executables[0]

    @property
    def checksums(self) -> str:
        """Name of the file with the published checksum."""
        if self.distribution is DENO_DISTRIBUTION:
            return self.file + ".sha256sum"
        if self.distribution is FFMPEG_DISTRIBUTION:
            return "checksums.sha256"
        if self.distribution is APPLICATION_DISTRIBUTION:
            return "SHA256SUMS.txt"
        return "SHA2-256SUMS"

    @property
    def title(self) -> str:
        """Name and version for messages."""
        return f"{self.distribution.label} {self.shown_version}"

    @property
    def shown_version(self) -> str:
        """Version for messages; FFmpeg builds are told apart by their date."""
        if self.distribution is not FFMPEG_DISTRIBUTION:
            return self.version
        number = ".".join(str(part) for part in version_number(self.version))
        built = re.search(r"\d{4}-\d{2}-\d{2}", self.build_tag)
        return f"{number} ({built.group()})" if built else number

    def age(self, now: datetime) -> timedelta | None:
        """How long the release has been public, if known."""
        return None if self.published is None else now - self.published

    def reported_by(self, version: str) -> bool:
        """Check whether the version reported by a program belongs to this release."""
        if self.distribution is FFMPEG_DISTRIBUTION:
            return re.fullmatch(re.escape(self.version) + r"(?:-[0-9]{8})?", version) is not None
        return version == self.version


def version_number(version: str) -> tuple[int, ...]:
    """Return the comparable part of a version: "n9.1-7-gb19b76de55" is (9, 1)."""
    match = re.match(r"n?(\d+(?:\.\d+)+)", version)
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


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
        api: str = GITHUB_API,
        origins: frozenset[str] = ALLOWED_ORIGINS,
    ) -> None:
        self.check_cancelled = check_cancelled
        self.base = base
        self.api = api
        self.opener = urllib.request.build_opener(_CheckedRedirects(origins))

    def releases(self, distribution: Distribution, channel: Channel) -> list[Release]:
        """Ask GitHub for the latest releases that can be downloaded, in no particular order."""
        # Only the repository matters here, not the version.
        repository = Release(channel, "", distribution).repository
        url = f"{self.api}/repos/{repository}/releases?per_page={RELEASES_PER_QUERY}"
        content = b"".join(self._read(url, QUERY_LIMIT_BYTES))
        try:
            entries = json.loads(content)
            if not isinstance(entries, list):
                raise ValueError("Not a list")
            found = [_parse_release(entry, distribution, channel) for entry in entries]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ManagedError("GitHub returned unrecognized release data") from exc
        return [release for release in found if release is not None]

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
        return self._read(url, limit_bytes, progress)

    def _read(
        self,
        url: str,
        limit_bytes: int,
        progress: Callable[[int], None] = lambda _percentage: None,
    ) -> Iterator[bytes]:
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
    return ManagedError(f"Could not connect to GitHub ({reason})")


def _parse_release(
    entry: dict[str, Any], distribution: Distribution, channel: Channel
) -> Release | None:
    """Read a release of the GitHub API, or return None if it cannot be offered."""
    if entry["draft"] or (entry["prerelease"] and channel == "stable"):
        return None
    tag = entry["tag_name"]
    if distribution is APPLICATION_DISTRIBUTION and (
        # An immutable release cannot be changed after it is published.
        entry.get("immutable") is not True or not tag.startswith("v")
    ):
        return None
    published = datetime.fromisoformat(entry["published_at"])
    sizes = {asset["name"]: int(asset["size"]) for asset in entry["assets"]}
    versions = [tag]
    if distribution in (DENO_DISTRIBUTION, APPLICATION_DISTRIBUTION):
        versions = [tag.removeprefix("v")]
    elif distribution is FFMPEG_DISTRIBUTION:
        # The rolling "latest" tag does not identify a build, and its files change.
        if not re.fullmatch(r"autobuild-[0-9]{4}(?:-[0-9]{2}){4}", tag):
            return None
        names = [re.fullmatch(r"ffmpeg-(n.+)-win64-gpl-shared-[0-9.]+\.zip", n) for n in sizes]
        versions = sorted((m.group(1) for m in names if m), key=version_number, reverse=True)
    for version in versions:
        if distribution.version.fullmatch(version):
            build_tag = tag if distribution is FFMPEG_DISTRIBUTION else ""
            release = Release(channel, version, distribution, build_tag, published)
            if release.file in sizes and release.checksums in sizes:
                return replace(release, size=sizes[release.file])
    return None


def newest(releases: list[Release], now: datetime, min_age: timedelta) -> Release | None:
    """Return the highest version that has been public for long enough."""
    ready = [r for r in releases if r.published is not None and now - r.published >= min_age]
    # Older branches also get releases, so the last one published may not be the highest.
    return max(ready, key=lambda r: (version_number(r.version), r.published), default=None)


class ReleaseCatalog:
    """Releases that maintenance can offer, with a cache that avoids asking at every start."""

    def __init__(self, client: ReleaseClient, cache_path: Path | None = None) -> None:
        self.client = client
        self.cache_path = cache_path or config_file().with_name("tool-releases.json")

    def eligible(self, distribution: Distribution, channel: Channel) -> Release | None:
        """Return the newest release that has passed the waiting period."""
        return newest(self.releases(distribution, channel), datetime.now(UTC), WAITING_PERIOD)

    def releases(
        self, distribution: Distribution, channel: Channel, *, refresh: bool = False
    ) -> list[Release]:
        """Return the latest releases, from the cache unless a new answer is requested."""
        key = f"{distribution.name}/{channel}"
        releases = None if refresh else self._cached(key, distribution, channel)
        if releases is None:
            releases = self.client.releases(distribution, channel)
            self._store(key, releases)
        return releases

    def required(self, distribution: Distribution) -> Release:
        """Return the stable release to install, or explain that there is none."""
        release = self.eligible(distribution, "stable")
        if release is None:
            raise ManagedError(
                f"GitHub has no {distribution.label} that has been public for "
                f"{WAITING_PERIOD.days} days"
            )
        return release

    def _cached(
        self, key: str, distribution: Distribution, channel: Channel
    ) -> list[Release] | None:
        try:
            entry = json.loads(self.cache_path.read_text(encoding="utf-8"))[key]
            if not 0 <= time.time() - entry["time"] < CACHE_SECONDS:
                return None
            result = []
            for version, tag, published, size in entry["releases"]:
                if not distribution.version.fullmatch(version) or not re.fullmatch(r"[\w-]*", tag):
                    return None
                date = datetime.fromisoformat(published)
                result.append(Release(channel, version, distribution, tag, date, int(size)))
            return result
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _store(self, key: str, releases: list[Release]) -> None:
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        rows = [
            [r.version, r.build_tag, r.published.isoformat(), r.size]
            for r in releases
            if r.published is not None
        ]
        try:
            atomic_text(
                self.cache_path, json.dumps({**data, key: {"time": time.time(), "releases": rows}})
            )
        except OSError:
            pass  # GitHub is asked again at the next start.
