"""Local tool validation and conservative, scoped winget maintenance."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import astuple, dataclass, replace
from pathlib import Path
from typing import Literal

from .processes import Cancelled, ProcessRunner
from .settings import config_file
from .storage import atomic_text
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


def windows_supported() -> bool:
    """Check whether automatic tool maintenance is available on this system."""
    return os.name == "nt"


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

    winget: ToolCopy | None = None
    previous: ToolStatus | None = None


def parse_winget_row(output: str, package: str) -> tuple[str, str | None] | None:
    """Read only exact package rows; headers and other localized prose are irrelevant."""
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output).replace("\r", "\n")
    for line in output.splitlines():
        match = re.search(rf"(?<!\S){re.escape(package)}\s+(.+?)\s*$", line)
        if match:
            columns = match.group(1).split()
            # --source winget can hide the Source column entirely.
            if columns[-1] == "winget":
                columns.pop()
            if len(columns) in {1, 2} and all(re.search(r"\d", value) for value in columns):
                return columns[0], columns[1] if len(columns) == 2 else None
    return None


def executable_origin(path: str, package: str) -> Origin:
    """Classify by real location, so winget links count as winget copies."""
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
    """Check, install and update the external tools."""

    CACHE_SECONDS = 6 * 60 * 60

    def __init__(
        self,
        cancel_event: threading.Event,
        cache_path: Path | None = None,
        tools_folder: Path | None = None,
    ) -> None:
        self.runner = ProcessRunner(cancel_event)
        self.stores = {
            spec.distribution: SourceStore(spec.distribution, tools_folder) for spec in SPECS
        }
        self.cache_path = cache_path or config_file().with_name("tool-updates.json")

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
                timeout=10,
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
                # Without the chosen copy, the others are what can replace it. Only yt-dlp
                # has copies worth listing: the others are not offered as managed tools yet.
                if status.spec is YT_DLP and (status.path or state.chosen.kind != "path"):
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

    def check_updates(self, statuses: list[ToolStatus]) -> list[ToolStatus]:
        """Return the statuses with the updates that winget offers."""
        self.runner.check_cancelled()
        statuses = [
            replace(
                s,
                update="unknown",
                available_version="",
                update_message="Not checked",
                inactive_update="",
            )
            for s in statuses
        ]
        if not windows_supported() or not shutil.which("winget"):
            return [
                replace(s, update_message="Update status unknown: winget is unavailable")
                for s in statuses
            ]
        fingerprint = hashlib.sha256(
            json.dumps(
                [
                    (s.spec.name, s.path, s.version, s.error, [astuple(c) for c in s.other_copies])
                    for s in statuses
                ]
            ).encode()
        ).hexdigest()
        try:
            cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
            if (
                cache["fingerprint"] == fingerprint
                and 0 <= time.time() - cache["time"] < self.CACHE_SECONDS
            ):
                rows = cache["rows"]
                if isinstance(rows, dict):
                    result = []
                    for status in statuses:
                        row = rows[status.spec.name]
                        if row["update"] not in {"current", "available", "unknown"}:
                            raise ValueError("Invalid cache")
                        if not all(
                            isinstance(row[k], str)
                            for k in (
                                "update",
                                "available_version",
                                "update_message",
                                "inactive_update",
                            )
                        ):
                            raise ValueError("Invalid cache")
                        result.append(
                            replace(
                                status,
                                update=row["update"],
                                available_version=row["available_version"],
                                update_message=row["update_message"],
                                inactive_update=row["inactive_update"],
                            )
                        )
                    return result
        except (OSError, ValueError, KeyError, TypeError):
            pass
        packages: dict[str, tuple[str, str | None] | None] = {}
        complete = True
        result = []
        for status in statuses:
            self.runner.check_cancelled()
            if not status.usable or (status.origin != "winget" and not status.shadows_winget):
                if status.origin == "managed":
                    message = 'Downloaded by this app; use "Try latest" in Tools to renew it'
                else:
                    complete = complete and not status.usable
                    message = (
                        "Update status unknown: executable is not a recognized "
                        "winget portable installation"
                    )
                result.append(replace(status, update_message=message))
                continue
            package = status.spec.package
            if package not in packages:
                try:
                    output = self.runner.run(
                        [
                            "winget",
                            "list",
                            "--id",
                            package,
                            "--exact",
                            "--source",
                            "winget",
                            "--accept-source-agreements",
                            "--disable-interactivity",
                        ],
                        capture_all=True,
                        timeout=12,
                    )
                    packages[package] = parse_winget_row(output, package)
                except Cancelled:
                    raise
                except (OSError, RuntimeError, TimeoutError):
                    packages[package] = None
            row = packages[package]
            complete = complete and row is not None
            if status.shadows_winget:
                # The active copy is not a winget one, so its own state stays unknown.
                reason = (
                    "This app uses the copy it downloaded, so updating with winget does not "
                    "change the one in use. The winget copy: "
                    if status.origin == "managed"
                    else "Another copy comes first in PATH, so updating with winget does not "
                    "change the one in use. The winget copy: "
                )
                if row is None:
                    reason += "update status unknown"
                elif row[1] is None:
                    reason += "up to date in the winget catalog"
                else:
                    reason += f"update available: {row[1]}"
                result.append(
                    replace(
                        status,
                        update_message=reason,
                        inactive_update=(row[1] or "") if row else "",
                    )
                )
            elif row is None:
                result.append(
                    replace(
                        status,
                        update_message="Update status unknown: package query failed "
                        "or returned unrecognized data",
                    )
                )
            elif row[1] is not None:
                result.append(
                    replace(
                        status,
                        update="available",
                        available_version=row[1],
                        update_message=f"Update available: {row[1]} (winget)",
                    )
                )
            else:
                result.append(
                    replace(
                        status, update="current", update_message="Up to date in the winget catalog"
                    )
                )
        # Cache only successful catalog results. Network failures are retried next startup.
        if complete:
            try:
                atomic_text(
                    self.cache_path,
                    json.dumps(
                        {
                            "time": time.time(),
                            "fingerprint": fingerprint,
                            "rows": {
                                s.spec.name: {
                                    "update": s.update,
                                    "available_version": s.available_version,
                                    "update_message": s.update_message,
                                    "inactive_update": s.inactive_update,
                                }
                                for s in result
                            },
                        }
                    ),
                )
            except OSError:
                pass
        return result

    def install_missing(self, statuses: list[ToolStatus], log: Callable[[str], None]) -> None:
        """Install or repair the packages of the tools that do not work.

        A damaged managed yt-dlp is left out: the user has to choose what replaces it.
        """
        statuses = [s for s in statuses if not s.damaged]
        if not windows_supported() or not shutil.which("winget"):
            raise RuntimeError(
                "Automatic maintenance requires Windows and winget. "
                "Install the listed tools manually and restart the app."
            )
        for package in sorted({s.spec.package for s in statuses if not s.usable}):
            broken = any(s.spec.package == package and s.path for s in statuses)
            log(f"Install: {package}")
            self.run_winget("install", package, log, force=broken)
        self.finish_maintenance(log)

    def run_winget(
        self,
        operation: Literal["install", "upgrade"],
        package: str,
        log: Callable[[str], None],
        *,
        force: bool = False,
    ) -> None:
        """Run one confirmed winget operation on one package."""
        self.runner.check_cancelled()
        command = [
            "winget",
            operation,
            "--id",
            package,
            "--exact",
            "--source",
            "winget",
            "--accept-package-agreements",
            "--accept-source-agreements",
            "--disable-interactivity",
        ]
        if force:
            command.append("--force")
        self.runner.run(command, on_line=lambda line: log(line[-1300:]) if line else None)

    def finish_maintenance(self, log: Callable[[str], None]) -> None:
        """Forget the cached update information, which is no longer valid."""
        self.runner.check_cancelled()
        try:
            self.cache_path.unlink(missing_ok=True)
        except OSError as exc:
            log(f"Could not clear the update cache: {exc}")
        log("Maintenance finished. Restart the app if PATH has changed.")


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
