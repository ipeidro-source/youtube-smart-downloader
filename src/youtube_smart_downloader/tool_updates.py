"""Confirmed winget updates: pins, pending updates and the last error of each tool."""

from __future__ import annotations

import json
import re
import shutil
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .processes import Cancelled
from .settings import config_file
from .storage import atomic_text
from .tools import SPECS, Recovery, ToolManager, ToolStatus, windows_supported
from .yt_dlp_source import Source

PACKAGES = tuple(dict.fromkeys(spec.package for spec in SPECS))
PIN_TIMEOUT_SECONDS = 12
MAX_ERROR_LENGTH = 200
GENERIC_ERROR = "winget did not finish correctly"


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
    """An update that winget offers for a package."""

    package: str
    installed: str
    available: str
    # False when the updated copy is hidden by another one that comes first in PATH.
    in_use: bool = True


@dataclass(frozen=True)
class UpdateState:
    """What the interface needs to know besides the tool statuses."""

    # None until winget has been asked.
    pins: PinState | None = None
    errors: tuple[UpdateError, ...] = ()
    # The yt-dlp that "Go back" would restore.
    previous: Source | None = None
    # Only when the managed yt-dlp is damaged.
    recovery: Recovery = Recovery()


def tool_label(package: str) -> str:
    """Name the tools of a package, such as "ffmpeg and ffprobe"."""
    return " and ".join(spec.name for spec in SPECS if spec.package == package)


def is_pinned(output: str, package: str) -> bool:
    """Look for the exact id as a whole word; columns and headers are localized."""
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output)
    return package.lower() in output.lower().split()


def available_updates(statuses: list[ToolStatus]) -> list[ToolUpdate]:
    """List one update per package, whether or not it is pinned."""
    updates: dict[str, ToolUpdate] = {}
    for status in statuses:
        package = status.spec.package
        if status.usable and status.update == "available":
            update = ToolUpdate(package, status.version, status.available_version)
        elif status.inactive_update:
            version = next((c.version for c in status.other_copies if c.origin == "winget"), "")
            update = ToolUpdate(package, version, status.inactive_update, in_use=False)
        else:
            continue
        updates.setdefault(package, update)
    return list(updates.values())


def pending_updates(statuses: list[ToolStatus], pins: PinState | None) -> list[ToolUpdate]:
    """List the updates that can be offered; none while the pins are unknown."""
    if pins is None or pins.error:
        return []
    return [u for u in available_updates(statuses) if u.package not in pins.packages]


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


class ToolUpdater:
    """Read pins and run updates. It never creates, changes or removes a pin."""

    def __init__(self, manager: ToolManager, errors_path: Path | None = None) -> None:
        self.manager = manager
        self.errors_path = errors_path or config_file().with_name("tool-update-errors.json")

    def read_pins(self) -> PinState:
        """Ask winget every time: a cached answer could override a newer pin."""
        if not windows_supported() or not shutil.which("winget"):
            return PinState(error="winget is unavailable")
        try:
            output = self.manager.runner.run(
                ["winget", "pin", "list", "--disable-interactivity"],
                capture_all=True,
                timeout=PIN_TIMEOUT_SECONDS,
            )
        except Cancelled:
            raise
        except TimeoutError:
            return PinState(error="winget did not answer in time")
        except (OSError, RuntimeError):
            return PinState(error="winget returned an error")
        return PinState(frozenset(p for p in PACKAGES if is_pinned(output, p)))

    def last_errors(self) -> tuple[UpdateError, ...]:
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

    def _store_error(self, package: str, message: str | None, log: Callable[[str], None]) -> None:
        """Replace the error of a package, or clear it when there is no message."""
        errors = [e for e in self.last_errors() if e.package != package]
        if message is not None:
            errors.append(UpdateError(package, date.today().isoformat(), message))
        try:
            self._write_errors(errors)
        except OSError as exc:
            log(f"Could not store the update result: {type(exc).__name__}")

    def _write_errors(self, errors: list[UpdateError]) -> None:
        if errors != list(self.last_errors()):
            atomic_text(self.errors_path, json.dumps([asdict(e) for e in errors]))

    def forget_solved_errors(self, statuses: list[ToolStatus]) -> None:
        """Clear the error of every package that is now current, however it was updated."""
        current = {s.spec.package for s in statuses if s.update == "current"}
        try:
            self._write_errors([e for e in self.last_errors() if e.package not in current])
        except OSError:
            pass  # The old error stays visible and is cleared after a later check.

    def update(self, packages: list[str], log: Callable[[str], None]) -> list[str]:
        """Update the confirmed packages and return those left out because of a pin."""
        pins = self.read_pins()
        if pins.error:
            raise RuntimeError(f"Nothing was updated: the winget pins are unknown ({pins.error}).")
        pinned = [package for package in packages if package in pins.packages]
        for package in pinned:
            log(f"Not updated because it is pinned in winget: {package}")
        for package in packages:
            if package not in pins.packages:
                self._update_package(package, log)
        self.manager.finish_maintenance(log)
        return pinned

    def _update_package(self, package: str, log: Callable[[str], None]) -> None:
        lines: deque[str] = deque(maxlen=30)

        def on_line(line: str) -> None:
            lines.append(line)
            log(line)

        # Cancelling is neither a failure nor a success, so it leaves the stored error as is.
        log(f"Upgrade: {package}")
        try:
            self.manager.run_winget("upgrade", package, on_line)
        except (OSError, RuntimeError, TimeoutError):
            self._store_error(package, short_error(list(lines)), log)
            raise
        self._store_error(package, None, log)
