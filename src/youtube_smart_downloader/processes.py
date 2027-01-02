"""Cancellable subprocesses. Cancellation never blocks the Tk event loop."""

from __future__ import annotations

import os
import queue
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import platforms

_EXIT_SECONDS = 1
"""Time for a process that was already finishing when taskkill could not stop it."""

_STOP_TIMEOUT_SECONDS = 5
"""Limit for taskkill, and for a stopped process to end."""

_POLL_SECONDS = 0.1
"""Interval to check if it has to stop while it passes or reads output, or waits for the end."""

_GROUP_POLL_SECONDS = 0.01
"""Interval to check if a stopped group has ended, which usually takes some milliseconds."""

_READER_TIMEOUT_SECONDS = 2
"""Limit for the thread that reads the output to end."""


class Cancelled(Exception):
    """The operation was cancelled and its child processes have been stopped."""


def _exits(process: subprocess.Popen[Any]) -> bool:
    try:
        process.wait(timeout=_EXIT_SECONDS)
    except subprocess.TimeoutExpired:
        return False
    return True


if sys.platform != "win32":

    def _is_running(stat_file: Path, group: int) -> bool:
        """Tell whether a process of Linux belongs to a group and has not ended."""
        try:
            fields = stat_file.read_bytes().rpartition(b")")[2].split()
        except OSError:
            return False
        state, threads = fields[0], int(fields[17])
        # A process that has ended is listed until its parent asks for its result, which may
        # never happen. Its first thread can also end before the others.
        return int(fields[2]) == group and (state not in (b"Z", b"X") or threads > 1)

    def _group_is_running(group: int) -> bool:
        try:
            os.killpg(group, 0)
        except (ProcessLookupError, PermissionError):
            # The group no longer exists. macOS denies the permission if all its processes have
            # ended but are still listed.
            return False
        if platforms.system() == "macos":
            return True
        return any(_is_running(path, group) for path in Path("/proc").glob("[0-9]*/stat"))


class ProcessRunner:
    """Run external programs that a cancellation event can stop."""

    def __init__(self, cancel_event: threading.Event) -> None:
        self.cancel_event = cancel_event

    def check_cancelled(self) -> None:
        """Raise Cancelled if the event is set."""
        if self.cancel_event.is_set():
            raise Cancelled()

    @staticmethod
    def stop_tree(process: subprocess.Popen[Any]) -> None:
        """Stop a process and its children. Raise RuntimeError if it cannot be confirmed.

        Outside Windows, its children are also stopped if it has already ended.
        """
        if sys.platform == "win32":
            if process.poll() is not None:
                return
            try:
                result = subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                    capture_output=True,
                    timeout=_STOP_TIMEOUT_SECONDS,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    check=False,
                )
                if result.returncode and not _exits(process):
                    process.kill()
                    process.wait(timeout=_STOP_TIMEOUT_SECONDS)
                    detail = result.stderr.decode(errors="replace")[-300:]
                    raise RuntimeError(
                        f"Could not confirm termination of the process tree: {detail}"
                    )
            except subprocess.TimeoutExpired as exc:
                process.kill()
                process.wait(timeout=_STOP_TIMEOUT_SECONDS)
                raise RuntimeError("Timed out while stopping the process tree") from exc
        else:
            deadline = time.monotonic() + _STOP_TIMEOUT_SECONDS
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass  # It has ended, as _group_is_running explains.
            process.wait(timeout=_STOP_TIMEOUT_SECONDS)
            # Its children can end later, and they keep their locks and files until then.
            while _group_is_running(process.pid):
                if time.monotonic() >= deadline:
                    raise RuntimeError("Could not confirm termination of the process tree")
                time.sleep(_GROUP_POLL_SECONDS)
            return
        process.wait(timeout=_STOP_TIMEOUT_SECONDS)

    def run(
        self,
        command: list[str],
        *,
        capture_all: bool = False,
        on_line: Callable[[str], None] | None = None,
        timeout: float | None = None,
    ) -> str:
        """Run a command and return its output. Stop its process tree if cancelled."""
        self.check_cancelled()
        flags = 0
        # Errors reach the user and the reports, so they must not include private paths.
        name = Path(command[0]).stem
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            env=platforms.tool_environment(),
            start_new_session=os.name != "nt",
        )
        output: queue.Queue[str | None] = queue.Queue(maxsize=256)
        reader_stop = threading.Event()

        def emit(line: str | None) -> None:
            while not reader_stop.is_set():
                try:
                    output.put(line, timeout=_POLL_SECONDS)
                    return
                except queue.Full:
                    pass

        def read() -> None:
            assert process.stdout is not None
            try:
                for line in process.stdout:
                    if reader_stop.is_set():
                        break
                    emit(line.rstrip("\r\n"))
            finally:
                emit(None)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        started = time.monotonic()

        def check() -> None:
            self.check_cancelled()
            if timeout is not None and time.monotonic() - started >= timeout:
                raise TimeoutError(f"{name} did not finish within {timeout:g} seconds")

        lines: list[str] | deque[str] = [] if capture_all else deque(maxlen=30)
        error_line = ""
        ended = False
        try:
            while True:
                check()
                try:
                    line = output.get(timeout=_POLL_SECONDS)
                except queue.Empty:
                    if not ended and process.poll() is not None:
                        # A program that it left running could keep its output open.
                        ended = True
                        self.stop_tree(process)
                    continue
                if line is None:
                    break
                lines.append(line)
                if line.startswith("ERROR:"):
                    error_line = line
                if on_line:
                    on_line(line)
            while process.poll() is None:
                check()
                self.cancel_event.wait(_POLL_SECONDS)
            self.check_cancelled()
            if process.returncode or error_line:
                detail = error_line or " ".join(list(lines)[-5:])
                raise RuntimeError(f"{name} failed: {detail[-700:]}")
            return "\n".join(lines)
        finally:
            reader_stop.set()
            try:
                self.stop_tree(process)
            finally:
                reader.join(timeout=_READER_TIMEOUT_SECONDS)
                if not reader.is_alive() and process.stdout is not None:
                    process.stdout.close()
