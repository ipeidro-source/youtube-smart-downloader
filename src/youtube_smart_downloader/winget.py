"""Tool maintenance through winget. It is disabled in every build: see WINGET_MAINTENANCE.

The application downloads its tools from GitHub instead. This module is kept, with its tests,
so that winget can be enabled again without writing it from scratch. Enabling it restores the
update checks, pins and updates of the winget copies; missing tools still come from GitHub.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from collections import deque
from collections.abc import Callable
from dataclasses import astuple, replace
from pathlib import Path
from typing import Literal

from .processes import Cancelled
from .settings import config_file
from .storage import atomic_text
from .tool_updates import PACKAGES, PinState, UpdateErrors, short_error
from .tools import ToolManager, ToolStatus, windows_supported

# While it is off, no winget process is started and the interface does not mention its pins.
WINGET_MAINTENANCE = False
# Limit for a query to winget, of a package or of the pins.
QUERY_TIMEOUT_SECONDS = 12


def is_pinned(output: str, package: str) -> bool:
    """Look for the exact id as a whole word; columns and headers are localized."""
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output)
    return package.lower() in output.lower().split()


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


class WingetMaintenance:
    """Check, install and update winget packages. It never changes a pin."""

    CACHE_SECONDS = 6 * 60 * 60

    def __init__(
        self,
        manager: ToolManager,
        cache_path: Path | None = None,
        errors: UpdateErrors | None = None,
    ) -> None:
        self.manager = manager
        self.runner = manager.runner
        self.cache_path = cache_path or config_file().with_name("tool-updates.json")
        self.errors = errors or UpdateErrors()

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
                        timeout=QUERY_TIMEOUT_SECONDS,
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

        A damaged managed copy is left out: the user has to choose what replaces it.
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

    def read_pins(self) -> PinState:
        """Ask winget every time: a cached answer could override a newer pin."""
        if not windows_supported() or not shutil.which("winget"):
            return PinState(error="winget is unavailable")
        try:
            output = self.runner.run(
                ["winget", "pin", "list", "--disable-interactivity"],
                capture_all=True,
                timeout=QUERY_TIMEOUT_SECONDS,
            )
        except Cancelled:
            raise
        except TimeoutError:
            return PinState(error="winget did not answer in time")
        except (OSError, RuntimeError):
            return PinState(error="winget returned an error")
        return PinState(frozenset(p for p in PACKAGES if is_pinned(output, p)))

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
        self.finish_maintenance(log)
        return pinned

    def _update_package(self, package: str, log: Callable[[str], None]) -> None:
        lines: deque[str] = deque(maxlen=30)

        def on_line(line: str) -> None:
            lines.append(line)
            log(line)

        # Cancelling is neither a failure nor a success, so it leaves the stored error as is.
        log(f"Upgrade: {package}")
        try:
            self.run_winget("upgrade", package, on_line)
        except (OSError, RuntimeError, TimeoutError):
            self.errors.store(package, short_error(list(lines)), log)
            raise
        self.errors.store(package, None, log)
