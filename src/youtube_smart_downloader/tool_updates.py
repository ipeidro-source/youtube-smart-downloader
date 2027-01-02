"""Updates that can be offered, and the last error of each tool."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path

from . import platforms
from .settings import config_file
from .storage import atomic_text
from .tool_releases import ManagedError, Release, ReleaseCatalog, version_number
from .tool_source import FFMPEG_DISTRIBUTION, Distribution
from .tools import SPECS, Recovery, ToolStatus

PACKAGES = tuple(dict.fromkeys(spec.package for spec in SPECS))
MAX_ERROR_LENGTH = 200
GENERIC_ERROR = "The update did not finish correctly"
NOT_MANAGED = "Not managed by this app"


@dataclass(frozen=True)
class PinState:
    """Packages pinned in winget, or the reason why the pins are unknown."""

    packages: frozenset[str] = frozenset()
    error: str = ""


@dataclass(frozen=True)
class UpdateError:
    """The last failed update of a package. The message has no paths or URLs."""

    package: str
    date: str
    message: str


@dataclass(frozen=True)
class ToolUpdate:
    """An update of the tools of a package."""

    package: str
    installed: str
    available: str
    # False when the updated copy is hidden by another one that comes first in PATH.
    in_use: bool = True
    # What is downloaded from GitHub; None when winget runs the update.
    release: Release | None = None


@dataclass(frozen=True)
class UpdateState:
    """What the interface needs to know besides the tool statuses."""

    # None unless winget maintenance is enabled and winget has been asked.
    pins: PinState | None = None
    errors: tuple[UpdateError, ...] = ()
    # The tools with a previous copy that "Go back" would restore.
    previous: tuple[Distribution, ...] = ()
    # Alternatives to the first damaged managed copy.
    recovery: Recovery = Recovery()


def tool_label(package: str) -> str:
    """Name the tools of a package, such as "ffmpeg and ffprobe"."""
    return " and ".join(spec.name for spec in SPECS if spec.package == package)


def shown_version(status: ToolStatus) -> str:
    """Version for messages; a build of FFmpeg is named only by its version number."""
    number = ".".join(str(part) for part in version_number(status.version))
    return (status.spec.distribution is FFMPEG_DISTRIBUTION and number) or status.version


def find_releases(statuses: list[ToolStatus], catalog: ReleaseCatalog) -> list[ToolStatus]:
    """Look for newer releases of the managed copies; the other ones are not queried.

    Nothing is queried on a computer for which there are no downloads.
    """
    found: dict[Distribution, ToolStatus] = {}
    result = []
    for status in statuses:
        if status.origin != "managed" or not platforms.can_download_tools():
            if status.update_message == "Not checked":
                status = replace(status, update_message=NOT_MANAGED)
            result.append(status)
            continue
        distribution = status.spec.distribution
        if distribution not in found:
            found[distribution] = _find_release(status, catalog)
        answer = found[distribution]
        result.append(
            replace(
                status,
                update=answer.update,
                available_version=answer.available_version,
                update_message=answer.update_message,
                release=answer.release,
            )
        )
    return result


def _find_release(status: ToolStatus, catalog: ReleaseCatalog) -> ToolStatus:
    source = status.source
    unknown = replace(status, update="unknown", available_version="", release=None)
    if source.channel is None:
        return replace(unknown, update_message="Update status unknown")
    try:
        release = catalog.eligible(status.spec.distribution, source.channel)
    except ManagedError as exc:
        return replace(unknown, update_message=f"Update status unknown: {exc}")
    if release is None:
        return replace(unknown, update_message="Update status unknown: no release was found")
    # Builds of the same FFmpeg version have the same number, so they are not announced.
    if version_number(release.version) <= version_number(source.version):
        return replace(unknown, update="current", update_message="Up to date")
    return replace(
        unknown,
        update="available",
        available_version=release.shown_version,
        update_message=f"Update available: {release.shown_version}",
        release=release,
    )


def available_updates(statuses: list[ToolStatus]) -> list[ToolUpdate]:
    """List one update per package, whether or not it is pinned."""
    updates: dict[str, ToolUpdate] = {}
    for status in statuses:
        package = status.spec.package
        if status.usable and status.update == "available":
            update = ToolUpdate(
                package, shown_version(status), status.available_version, release=status.release
            )
        elif status.inactive_update:
            version = next((c.version for c in status.other_copies if c.origin == "winget"), "")
            update = ToolUpdate(package, version, status.inactive_update, in_use=False)
        else:
            continue
        updates.setdefault(package, update)
    return list(updates.values())


def pending_updates(statuses: list[ToolStatus], pins: PinState | None) -> list[ToolUpdate]:
    """List the updates that can be offered; none of winget while its pins are unknown."""
    allowed = pins is not None and not pins.error
    pinned = pins.packages if pins is not None else frozenset()
    return [
        update
        for update in available_updates(statuses)
        if update.release is not None or (allowed and update.package not in pinned)
    ]


def short_error(lines: list[str]) -> str:
    """Keep the last readable lines, dropping any line that contains a path or URL."""
    private = re.compile(r"\\|://|\b[a-z]:/|(?:^|\s)[/~]\S", re.IGNORECASE)
    readable = [
        " ".join(line.split())
        for line in lines
        # Without three letters in a row it is a spinner or a progress bar.
        if not private.search(line) and re.search(r"[^\W\d_]{3}", line) and "█" not in line
    ]
    return " ".join(readable[-2:])[:MAX_ERROR_LENGTH] or GENERIC_ERROR


class UpdateErrors:
    """The stored error of the last failed update of each package."""

    def __init__(self, errors_path: Path | None = None) -> None:
        self.errors_path = errors_path or config_file().with_name("tool-update-errors.json")

    def load(self) -> tuple[UpdateError, ...]:
        """Read the stored errors; an unreadable file counts as no errors."""
        try:
            rows = json.loads(self.errors_path.read_text(encoding="utf-8"))
            errors = tuple(UpdateError(**row) for row in rows)
        except (OSError, ValueError, TypeError):
            return ()
        return tuple(
            e
            for e in errors
            if e.package in PACKAGES and isinstance(e.date, str) and isinstance(e.message, str)
        )

    def store(self, package: str, message: str | None, log: Callable[[str], None]) -> None:
        """Replace the error of a package, or clear it when there is no message."""
        errors = [e for e in self.load() if e.package != package]
        if message is not None:
            errors.append(UpdateError(package, date.today().isoformat(), message))
        try:
            self._write(errors)
        except OSError as exc:
            log(f"Could not store the update result: {type(exc).__name__}")

    def _write(self, errors: list[UpdateError]) -> None:
        if errors != list(self.load()):
            atomic_text(self.errors_path, json.dumps([asdict(e) for e in errors]))

    def forget_solved(self, statuses: list[ToolStatus]) -> None:
        """Clear the errors of what is now current, however it was updated, or not managed.

        Version 0.3 stored errors of winget, which nothing else would clear.
        """
        solved = {
            s.spec.package
            for s in statuses
            if s.update == "current" or s.update_message == NOT_MANAGED
        }
        try:
            self._write([e for e in self.load() if e.package not in solved])
        except OSError:
            pass  # The old error stays visible and is cleared after a later check.
