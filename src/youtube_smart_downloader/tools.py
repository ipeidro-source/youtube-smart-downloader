"""Find and check the copies of the external tools that the application uses."""

from __future__ import annotations

import os
import re
import shutil
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from . import platforms
from .processes import Cancelled, ProcessRunner
from .tool_releases import Release
from .tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Distribution,
    Source,
    SourceState,
    SourceStore,
)


@dataclass(frozen=True)
class ToolSpec:
    """External tool that the application needs, and where it can come from."""

    name: str
    # Its winget package.
    package: str
    description: str
    version_pattern: str
    # What the application downloads from GitHub to provide it.
    distribution: Distribution


SPECS = (
    ToolSpec(
        "yt-dlp",
        "yt-dlp.yt-dlp",
        "YouTube metadata and downloads",
        r"^(\d{4}\.\d{2}\.\d{2}\S*)",
        YT_DLP_DISTRIBUTION,
    ),
    ToolSpec(
        "ffmpeg",
        "yt-dlp.FFmpeg",
        "Video/audio merging and conversion",
        r"^ffmpeg version (\S+)",
        FFMPEG_DISTRIBUTION,
    ),
    ToolSpec(
        "ffprobe",
        "yt-dlp.FFmpeg",
        "Downloaded media validation (included with FFmpeg)",
        r"^ffprobe version (\S+)",
        FFMPEG_DISTRIBUTION,
    ),
    ToolSpec(
        "deno",
        "DenoLand.Deno",
        "JavaScript runtime used by yt-dlp",
        r"^deno (\d+\.\d+\.\d+\S*)",
        DENO_DISTRIBUTION,
    ),
)


YT_DLP = SPECS[0]

Origin = Literal["winget", "managed", "other"]

VERSION_TIMEOUT_SECONDS = 5.0
# The official executable unpacks itself on every run, which takes seconds. Reporting a slow
# copy as broken would block downloads.
YT_DLP_TIMEOUT_SECONDS = 30.0
# Limit to list the impersonation targets of yt-dlp.
IMPERSONATION_TIMEOUT_SECONDS = 10


def windows_supported() -> bool:
    """Check whether automatic tool maintenance is available on this system."""
    return platforms.on_windows()


@dataclass(frozen=True)
class ToolCopy:
    """An installed copy of a tool that is not the one in use."""

    path: str
    origin: Origin
    version: str = ""


@dataclass(frozen=True)
class ToolStatus:
    """Result of checking the copy of a tool that is in use."""

    spec: ToolSpec
    path: str = ""
    version: str = ""
    error: str = ""
    update: Literal["unknown", "current", "available"] = "unknown"
    available_version: str = ""
    update_message: str = "Not checked"
    other_copies: tuple[ToolCopy, ...] = ()
    # Version that winget offers for its own copy when another one hides it.
    inactive_update: str = ""
    source: Source = Source()
    # What an update of a managed copy would install.
    release: Release | None = None

    @property
    def usable(self) -> bool:
        """True when the tool was found and ran correctly."""
        return bool(self.path and self.version and not self.error)

    @property
    def origin(self) -> Origin:
        """Where the copy in use comes from."""
        if self.source.kind == "managed":
            return "managed"
        return executable_origin(self.path, self.spec.package)

    @property
    def damaged(self) -> bool:
        """True when the copy managed by the application must not be used."""
        return self.source.kind == "managed" and not self.usable

    @property
    def shadows_winget(self) -> bool:
        """True when winget maintenance would update a copy that is not in use."""
        return self.origin != "winget" and any(
            copy.origin == "winget" for copy in self.other_copies
        )


@dataclass(frozen=True)
class Recovery:
    """The working alternatives to a damaged managed copy."""

    winget: ToolStatus | None = None
    others: tuple[ToolStatus, ...] = ()


def executable_origin(path: str, package: str) -> Origin:
    """Classify by real location, so winget links count as winget copies."""
    if not platforms.on_windows():
        return "other"  # WSL can also list the folders of Windows.
    try:
        resolved = Path(path).resolve().as_posix().lower()
    except OSError:
        return "other"
    return "winget" if f"/winget/packages/{package.lower()}_" in resolved else "other"


def resolve_in_path(name: str) -> str:
    """Return the absolute path of the first copy of a tool in PATH, or an empty string.

    Launching the bare name could start a different copy: Windows does not search in
    the same order as shutil.which.
    """
    found = shutil.which(name)
    return os.path.abspath(found) if found else ""


@dataclass(frozen=True)
class ToolPaths:
    """Absolute path of the active copy of each tool; empty when there is none."""

    yt_dlp: str = ""
    ffmpeg: str = ""
    ffprobe: str = ""
    deno: str = ""

    @classmethod
    def in_path(cls) -> ToolPaths:
        """Resolve every tool from PATH, without checking them."""
        return cls(*(resolve_in_path(n) for n in ("yt-dlp", "ffmpeg", "ffprobe", "deno")))

    @classmethod
    def active(cls, statuses: list[ToolStatus]) -> ToolPaths:
        """Collect the paths already resolved by a tool check."""
        paths = {status.spec.name: status.path for status in statuses}
        return cls(*(paths.get(n, "") for n in ("yt-dlp", "ffmpeg", "ffprobe", "deno")))

    def missing(self) -> list[str]:
        """Return the names of the tools whose file does not exist."""
        paths = {
            "yt-dlp": self.yt_dlp,
            "ffmpeg": self.ffmpeg,
            "ffprobe": self.ffprobe,
            "deno": self.deno,
        }
        return [name for name, path in paths.items() if not path or not Path(path).is_file()]


def find_winget_copy(spec: ToolSpec) -> str:
    """Return the winget copy even if another one comes first in PATH, or an empty string."""
    copies = find_other_copies(spec, "")
    return next((copy.path for copy in copies if copy.origin == "winget"), "")


def _file_identity(path: str) -> str:
    """Identify a file regardless of links and, on Windows, of letter case."""
    return os.path.normcase(os.path.realpath(path))


def find_other_copies(spec: ToolSpec, active: str) -> tuple[ToolCopy, ...]:
    """List the distinct copies in PATH other than the active one, in PATH order."""
    extensions = (
        os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if os.name == "nt" else [""]
    )
    seen = {_file_identity(active)}
    copies = []
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        for extension in extensions:
            path = os.path.abspath(os.path.join(directory, spec.name + extension))
            if not os.path.isfile(path) or not os.access(path, os.X_OK):
                continue
            identity = _file_identity(path)
            if identity not in seen:
                seen.add(identity)
                copies.append(ToolCopy(path, executable_origin(path, spec.package)))
            # Like shutil.which, only the first matching extension of a folder counts.
            break
    return tuple(copies)


class ToolManager:
    """Resolve, check and run the external tools."""

    def __init__(
        self,
        cancel_event: threading.Event,
        tools_folder: Path | None = None,
    ) -> None:
        self.runner = ProcessRunner(cancel_event)
        self.stores = {
            spec.distribution: SourceStore(spec.distribution, tools_folder) for spec in SPECS
        }

    def store(self, distribution: Distribution) -> SourceStore:
        """Return the record of the chosen source of a distribution."""
        return self.stores[distribution]

    @staticmethod
    def programs(distribution: Distribution) -> list[tuple[ToolSpec, str]]:
        """List the tools of a distribution with their file names."""
        specs = [spec for spec in SPECS if spec.distribution is distribution]
        return list(zip(specs, distribution.executables, strict=True))

    def impersonation_targets(self, yt_dlp: str) -> list[str]:
        """Only advertise installed browser families; probing never needs the network."""
        try:
            output = self.runner.run(
                [yt_dlp, "--ignore-config", "--list-impersonate-targets"],
                capture_all=True,
                timeout=IMPERSONATION_TIMEOUT_SECONDS,
            )
        except (OSError, RuntimeError, ValueError, TimeoutError):
            return []
        return parse_impersonation_targets(output)

    def probe(self) -> list[ToolStatus]:
        """Run every tool to get its version. It does not use the network."""
        result = []
        for distribution in dict.fromkeys(spec.distribution for spec in SPECS):
            self.runner.check_cancelled()
            state = self.store(distribution).load()
            for status in self.check_distribution(distribution, state, state.chosen):
                # Without the chosen copy, the others are what can replace it.
                if status.path or state.chosen.kind != "path":
                    copies = find_other_copies(status.spec, status.path)
                    status = replace(status, other_copies=copies)
                result.append(status)
        return result

    def check_distribution(
        self, distribution: Distribution, state: SourceState, source: Source
    ) -> list[ToolStatus]:
        """Check one source of the tools of a distribution.

        The programs of a managed copy only run if all its files are intact.
        """
        store = self.store(distribution)
        problem = store.problem(state, source) if source.kind == "managed" else ""
        result = []
        for spec, executable in self.programs(distribution):
            missing = ""
            if source.kind == "managed":
                path = str(store.path(source, executable)) if source.version else ""
            elif source.kind == "winget":
                path, missing = find_winget_copy(spec), "The copy installed by winget was not found"
            else:
                path, missing = resolve_in_path(spec.name), "Not found on PATH"
            status = ToolStatus(spec, path=path, source=source)
            if problem or not path:
                result.append(replace(status, error=problem or missing))
            else:
                result.append(self._check(status))
        return result

    def _check(self, status: ToolStatus) -> ToolStatus:
        """Run the tool to complete its version, or the error that prevents using it."""
        try:
            return replace(status, version=self.version(status.spec, status.path))
        except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
            return replace(status, error=str(exc))

    def version(self, spec: ToolSpec, path: str, timeout: float | None = None) -> str:
        """Run an executable and return the version it reports."""
        if timeout is None:
            timeout = YT_DLP_TIMEOUT_SECONDS if spec is YT_DLP else VERSION_TIMEOUT_SECONDS
        flag = "-version" if spec.name in {"ffmpeg", "ffprobe"} else "--version"
        output = self.runner.run([path, flag], capture_all=True, timeout=timeout)
        match = re.search(spec.version_pattern, output, re.M)
        if not match:
            raise ValueError("Unrecognized version output")
        return match.group(1)

    def inspect_copies(self, statuses: list[ToolStatus]) -> list[ToolStatus]:
        """Add the version of the inactive copies; a copy that fails keeps it empty.

        Separate from probe() so that extra copies do not delay readiness.
        """
        result = []
        for status in statuses:
            copies = []
            for copy in status.other_copies:
                try:
                    copies.append(replace(copy, version=self.version(status.spec, copy.path)))
                except Cancelled:
                    raise
                except (OSError, RuntimeError, ValueError, TimeoutError):
                    copies.append(copy)
            result.append(replace(status, other_copies=tuple(copies)))
        return result


def parse_impersonation_targets(output: str) -> list[str]:
    """Return the browser families that yt-dlp can impersonate."""
    families = set()
    for line in output.splitlines():
        columns = line.split()
        if len(columns) == 3 and columns[2] == "curl_cffi":
            client = columns[0].lower().split("-", 1)[0]
            if re.fullmatch(r"[a-z]+", client):
                families.add(client)
    return sorted(families)
