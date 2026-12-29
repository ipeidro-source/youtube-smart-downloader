"""Update of the Windows executable from its GitHub releases, without the interface.

An installed version starts a newer one with the options --smoke-test and --after-update and
reads the file that it writes. Every future version has to keep both options and that file.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from . import APP_NAME, PROJECT_URL, __version__
from .managed_tools import FIRST_RUN_TIMEOUT_SECONDS
from .processes import ProcessRunner
from .settings import config_file
from .storage import atomic_text
from .tool_releases import (
    APPLICATION_DISTRIBUTION,
    DOWNLOAD_LIMIT_BYTES,
    ManagedError,
    Release,
    ReleaseCatalog,
    ReleaseClient,
    version_number,
)
from .tool_source import managed_folder

if sys.platform == "win32":
    import msvcrt

SMOKE_TEST_OPTION = "--smoke-test"
AFTER_UPDATE_OPTION = "--after-update"

CONFIRMATION_SECONDS = 60.0
"""Limit for the new version to confirm that its window is open."""

FILE_RETRY_SECONDS = 5.0
"""How long a renaming or deletion is tried again, because an antivirus can hold the file."""

CLEANING_SECONDS = 10.0
"""Limit to delete the files of an earlier update, whose process may still be ending."""

GATE_SECONDS = 5.0
"""How long to wait for another process that is starting, checking or updating."""

INSTANCES = 64
"""Windows of the application that can be open at the same time."""

_POLL_SECONDS = 0.1
"""Interval to look again at a file, a lock or a process."""

_CLEANING_POLL_SECONDS = 0.5
"""Interval between two attempts to clean."""

# Only the test executables of scripts/build_windows.py --update-origin include this file.
ORIGIN_FILE = "update-origin.txt"

_BLOCKED = "Windows or the antivirus may be blocking it."


class UpdateError(ManagedError):
    """An explained failure that leaves the current version working under its name."""

    def __init__(self, message: str, *, offer_page: bool = False) -> None:
        super().__init__(message)
        # The user can still update by hand from the release page.
        self.offer_page = offer_page


class RestoreError(RuntimeError):
    """The current version could not get its name back, so its process must only end."""


class StartError(RuntimeError):
    """An explained reason to end before opening the window."""


def supported() -> bool:
    """Tell whether this is the Windows executable, the only one that can update itself."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def release_page(release: Release) -> str:
    """Return the address of the page that says what is new."""
    return f"{PROJECT_URL}/releases/tag/{release.tag}"


def release_client(check_cancelled: Callable[[], None]) -> ReleaseClient:
    """Read the releases from GitHub, or from the local server of a test executable."""
    folder = getattr(sys, "_MEIPASS", None)
    if folder is not None:
        try:
            origin = (Path(folder) / ORIGIN_FILE).read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            pass
        else:
            return ReleaseClient(
                check_cancelled, base=origin, api=origin, origins=frozenset({origin})
            )
    return ReleaseClient(check_cancelled)


def find_update(
    client: ReleaseClient,
    *,
    refresh: bool = False,
    current: str = __version__,
    cache_path: Path | None = None,
) -> Release | None:
    """Return the highest published version, if it is newer than the current one.

    Its cache is not the one of the tools, because both are looked up at the same time.
    """
    path = cache_path or config_file().with_name("application-release.json")
    releases = ReleaseCatalog(client, path).releases(
        APPLICATION_DISTRIBUTION, "stable", refresh=refresh
    )
    newer = [r for r in releases if version_number(r.version) > version_number(current)]
    return max(newer, key=lambda r: version_number(r.version), default=None)


# Contract between versions


def write_result(path: Path, version: str = __version__) -> None:
    """Tell the version that started this one that it works."""
    atomic_text(path, json.dumps({"status": "ok", "version": version}))


def reports_version(path: Path, version: str) -> bool:
    """Check the file written by the new version; any other content is not valid."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("status") == "ok" and data.get("version") == version


# Other instances


def _lock(file: int, offset: int) -> bool:
    """Lock one byte, or return False if another process has it."""
    if sys.platform == "win32":
        os.lseek(file, offset, os.SEEK_SET)
        try:
            msvcrt.locking(file, msvcrt.LK_NBLCK, 1)
            return True
        except OSError as exc:
            if exc.errno == errno.EACCES:
                return False
            raise
    else:
        raise OSError(errno.ENOTSUP, "Only Windows is supported")


def _unlock(file: int, offset: int) -> None:
    if sys.platform == "win32":
        os.lseek(file, offset, os.SEEK_SET)
        msvcrt.locking(file, msvcrt.LK_UNLCK, 1)


class Instances:
    """The windows of the application that this Windows user has open, in any folder.

    Each one keeps a byte of a file locked, and Windows releases it when its process ends. The
    first byte is a gate: nobody else can start or update while a process has it.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or managed_folder().with_name("instances.lock")
        self._file: int | None = None
        self._byte = 0
        self._gate_closed = False

    def enter(self, *, use_gate: bool = True) -> None:
        """Take a place until the process ends.

        If the file cannot be used, the application works, but cannot update itself.

        Args:
            use_gate: False after an update, because the earlier process keeps the gate closed.

        Raises:
            StartError: The application is being updated, or too many windows are open.
        """
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file = os.open(self.path, os.O_RDWR | os.O_CREAT)
            if use_gate and not self._close_gate(GATE_SECONDS):
                raise StartError(f"{APP_NAME} is being updated. It will open when it finishes.")
            if use_gate and os.fstat(self._file).st_size <= INSTANCES:
                os.ftruncate(self._file, INSTANCES + 1)
            free = (byte for byte in self._places() if _lock(self._file, byte))
            self._byte = next(free, 0)
            if not self._byte:
                raise StartError(f"Too many windows of {APP_NAME} are open. Close some of them.")
            self.open_gate()
        except (OSError, StartError) as exc:
            self.leave()
            if isinstance(exc, StartError):
                raise

    def leave(self) -> None:
        """Release everything, as the end of the process does."""
        self.open_gate()
        if self._file is not None:
            os.close(self._file)
        self._file, self._byte = None, 0

    @property
    def known(self) -> bool:
        """Tell whether the other instances can be detected."""
        return self._byte > 0

    def reserve(self, wait_seconds: float = GATE_SECONDS) -> None:
        """Close the gate, and leave it closed only if no other instance is open.

        Raises:
            UpdateError: There is another instance, or it cannot be determined.
        """
        try:
            if not self.known:
                raise OSError(errno.ENOLCK, "The instances are unknown")
            alone = self._close_gate(wait_seconds) and not self._others()
        except OSError as exc:
            self.open_gate()
            raise UpdateError(
                f"The application could not check whether other windows of {APP_NAME} are open, "
                "so it cannot update itself.",
                offer_page=True,
            ) from exc
        if not alone:
            self.open_gate()
            raise UpdateError(
                f"Another window of {APP_NAME} is open. Close the other windows and try again."
            )

    def open_gate(self) -> None:
        """Let other instances start."""
        if self._gate_closed and self._file is not None:
            self._gate_closed = False
            try:
                _unlock(self._file, 0)
            except OSError:
                pass  # Windows releases it when the process ends.

    def _places(self) -> range:
        return range(1, INSTANCES + 1)

    def _close_gate(self, wait_seconds: float) -> bool:
        assert self._file is not None
        deadline = time.monotonic() + wait_seconds
        while not _lock(self._file, 0):
            if time.monotonic() >= deadline:
                return False
            time.sleep(_POLL_SECONDS)
        self._gate_closed = True
        return True

    def _others(self) -> bool:
        assert self._file is not None
        for byte in self._places():
            if byte != self._byte:
                if not _lock(self._file, byte):
                    return True
                _unlock(self._file, byte)
        return False


# Files


def current_executable() -> Path:
    """Return the running executable, with its complete name."""
    return Path(sys.executable).resolve()


def previous_path(executable: Path) -> Path:
    """Return where the replaced version waits until the new one confirms."""
    return executable.with_name(f"{executable.stem}.ytsd-previous.exe")


def _new_download(executable: Path) -> Path:
    return executable.with_name(f"{executable.stem}.ytsd-update-{secrets.token_hex(4)}.exe")


def leftovers(executable: Path) -> list[Path]:
    """List the files of earlier updates of this executable, and nothing else."""
    name = re.compile(
        re.escape(executable.stem) + r"\.ytsd-(?:previous|update-[0-9a-z_]+)\.exe", re.IGNORECASE
    )
    try:
        return [path for path in executable.parent.iterdir() if name.fullmatch(path.name)]
    except OSError:
        return []


def clean(executable: Path, instances: Instances, stop: threading.Event) -> None:
    """Delete the files of earlier updates, unless another instance could be using them.

    The gate is only closed during each attempt, so another window can open meanwhile.
    """
    deadline = time.monotonic() + CLEANING_SECONDS
    while instances.known and not stop.is_set() and leftovers(executable):
        try:
            instances.reserve(wait_seconds=0)
        except UpdateError:
            pass  # The earlier process can still be ending.
        else:
            try:
                for path in leftovers(executable):
                    try:
                        _remove(path)
                    except OSError:
                        pass  # It is tried again now and at the next start.
            finally:
                instances.open_gate()
        if time.monotonic() >= deadline or stop.wait(_CLEANING_POLL_SECONDS):
            return


def _retry(operation: Callable[[], object]) -> None:
    deadline = time.monotonic() + FILE_RETRY_SECONDS
    while True:
        try:
            operation()
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(_POLL_SECONDS)


def _remove(path: Path) -> None:
    """Delete a file, also if the user had marked the executable as read-only."""
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        # Windows renames a read-only file but does not delete it.
        path.chmod(stat.S_IREAD | stat.S_IWRITE)
        path.unlink(missing_ok=True)


def _delete(path: Path) -> None:
    """Delete a file of the update; if it is in use, the next start does it."""
    try:
        _retry(lambda: _remove(path))
    except OSError:
        pass


class Updater:
    """Replace the running executable with a newer version that the user has confirmed.

    After the first renaming, the executable cannot import modules from its own file any more.
    So this module imports at its beginning everything that replace() needs.
    """

    def __init__(
        self,
        instances: Instances,
        runner: ProcessRunner,
        client: ReleaseClient,
        log: Callable[[str], None],
        *,
        executable: Path | None = None,
    ) -> None:
        self.instances = instances
        self.runner = runner
        self.client = client
        self.log = log
        self.executable = executable or current_executable()
        self.previous = previous_path(self.executable)

    def prepare(self, release: Release, progress: Callable[[int], None]) -> Path:
        """Download, verify and test the new version, without changing the current one.

        Raises:
            ManagedError: The reason why it cannot be used. The download has been deleted.
            Cancelled: The user cancelled. The download has been deleted.
        """
        self.instances.reserve()
        self.instances.open_gate()
        staged = _new_download(self.executable)
        try:
            # tempfile would try again for a very long time in a folder without permission.
            stream = staged.open("xb")
        except OSError as exc:
            raise UpdateError(
                "The application cannot write in its own folder, so it cannot update itself "
                f"({exc.strerror}).",
                offer_page=True,
            ) from exc
        try:
            with stream:
                self._download(release, stream, progress)
            self._test(staged, release.version)
        except BaseException:
            _delete(staged)
            raise
        return staged

    def discard(self, staged: Path) -> None:
        """Delete a download that is not going to be used."""
        _delete(staged)

    def _download(
        self, release: Release, stream: IO[bytes], progress: Callable[[int], None]
    ) -> None:
        self.log(f"Downloading {release.title}...")
        expected = self.client.expected_sha256(release)
        digest = hashlib.sha256()
        for chunk in self.client.read(release, release.file, DOWNLOAD_LIMIT_BYTES, progress):
            digest.update(chunk)
            try:
                stream.write(chunk)
                stream.flush()
            except OSError as exc:
                raise UpdateError(
                    "There is not enough space on the disk."
                    if exc.errno == errno.ENOSPC
                    else f"The new version could not be saved ({exc.strerror})."
                ) from exc
        if digest.hexdigest() != expected:
            raise UpdateError("The downloaded file does not match its published checksum.")

    def _test(self, staged: Path, version: str) -> None:
        """Run the new version once, without showing it."""
        self.log("Testing the new version...")
        folder = Path(tempfile.mkdtemp(prefix="ytsd-update-"))
        result = folder / "smoke-test.json"
        try:
            self.runner.run(
                [str(staged), SMOKE_TEST_OPTION, str(result)], timeout=FIRST_RUN_TIMEOUT_SECONDS
            )
            if not reports_version(result, version):
                raise UpdateError(f"The new version did not pass its test. {_BLOCKED}")
        except (OSError, RuntimeError) as exc:
            if isinstance(exc, UpdateError):
                raise
            raise UpdateError(f"The new version does not start. {_BLOCKED}") from exc
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def replace(self, staged: Path, version: str) -> None:
        """Put the new version in the place of the current one and wait until it is open.

        The gate has to be closed. It stays closed after a success, until this process ends.

        Raises:
            UpdateError: The current version has its name again and can continue.
            RestoreError: It could not get its name back.
        """
        try:
            folder = Path(tempfile.mkdtemp(prefix="ytsd-update-"))
            try:
                self._swap(staged)
                self._open_new(folder / "started.json", staged, version)
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError as exc:
            self.discard(staged)
            self.instances.open_gate()
            raise UpdateError(f"The application could not be replaced ({exc.strerror}).") from exc
        except BaseException:
            self.instances.open_gate()
            raise

    def _swap(self, staged: Path) -> None:
        """Rename both executables, or leave the current one as it was and raise OSError."""
        self.log("Replacing the application...")
        _retry(lambda: _remove(self.previous))
        _retry(lambda: self.executable.rename(self.previous))
        try:
            _retry(lambda: staged.rename(self.executable))
        except OSError:
            self._return_name()
            raise

    def _open_new(self, result: Path, staged: Path, version: str) -> None:
        self.log(f"Opening version {version}...")
        process: subprocess.Popen[Any] | None = None
        try:
            process = self._start(result)
            self._wait(process, result, version)
        except Exception as exc:
            self.log("Restoring the previous version...")
            self._restore(process, staged)
            raise UpdateError(
                f"The new version did not open, so the previous one was restored. {_BLOCKED}"
            ) from exc

    def _start(self, result: Path) -> subprocess.Popen[Any]:
        """Open the new version, which continues when this process ends."""
        return subprocess.Popen(
            [str(self.executable), AFTER_UPDATE_OPTION, str(result)],
            # Without it, PyInstaller would take it for a child of this process, whose files
            # are deleted at its end.
            env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
            start_new_session=os.name != "nt",
        )

    def _wait(self, process: subprocess.Popen[Any], result: Path, version: str) -> None:
        deadline = time.monotonic() + CONFIRMATION_SECONDS
        while True:
            # Checked before the file, which can be written just before the end.
            ended = process.poll() is not None
            if reports_version(result, version):
                return
            if ended:
                raise RuntimeError("The new version ended without confirming")
            if time.monotonic() >= deadline:
                raise TimeoutError("The new version did not confirm in time")
            time.sleep(_POLL_SECONDS)

    def _restore(self, process: subprocess.Popen[Any] | None, staged: Path) -> None:
        if process is not None:
            try:
                ProcessRunner.stop_tree(process)
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass  # Windows also allows renaming an executable that is running.
        # It is renamed and not deleted, because it could be in use.
        self._return_name(lambda: self.executable.rename(staged))
        self.discard(staged)

    def _return_name(self, make_room: Callable[[], object] = lambda: None) -> None:
        def move_new() -> None:
            try:
                make_room()
            except FileNotFoundError:
                pass  # The antivirus may have removed the new version.

        try:
            _retry(move_new)
            _retry(lambda: self.previous.rename(self.executable))
        except OSError as exc:
            raise RestoreError(
                "The update failed and the previous version could not get its name back "
                f"({exc.strerror}).\n\nClose this window and open the folder of the application. "
                f'If "{self.executable.name}" is there, delete it. Then rename '
                f'"{self.previous.name}" to "{self.executable.name}".'
            ) from exc
