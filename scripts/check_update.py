"""Check on Windows and Linux that packaged executables can replace themselves and recover.

It builds small one-file executables that use the real app_update module. They are temporary
and never published.
"""

import argparse
import json
import os
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from package_release import PACKAGES, package_folder
from serve_update import ReleaseServer

from youtube_smart_downloader import __version__, platforms

ON_WINDOWS = platforms.on_windows()
SUFFIX = ".exe" if ON_WINDOWS else ""
EXECUTABLE_MODE = 0o750
"""Permissions of the old executable on Linux, which the new one has to keep."""

OLD_VERSION = "0.0.1"
# Version of each small executable, and what it does when it is opened after an update.
CONFIRMS, ENDS, STAYS = "9.0.1", "9.0.2", "9.0.3"
SMALL_CONFIRMATION_SECONDS = 30
STEP_TIMEOUT_SECONDS = 150
END_TIMEOUT_SECONDS = 30
POLL_SECONDS = 0.2

PROGRAM = r'''
"""Small application that updates itself. Its version decides what it does."""
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from youtube_smart_downloader import app_update, platforms
from youtube_smart_downloader.processes import ProcessRunner
from youtube_smart_downloader.tool_releases import ReleaseClient

VERSION = (Path(sys._MEIPASS) / "small-version.txt").read_text(encoding="utf-8")


def note(name, **values):
    path = Path(os.environ["SMALL_UPDATER_NOTES"]) / f"{name}.json"
    app_update.atomic_text(path, json.dumps(values))


def update(origin, break_download):
    app_update.CONFIRMATION_SECONDS = float(os.environ["SMALL_UPDATER_SECONDS"])
    instances = app_update.Instances()
    instances.enter()
    client = ReleaseClient(lambda: None, base=origin, api=origin, origins=frozenset({origin}))
    steps = []
    updater = app_update.Updater(
        instances, ProcessRunner(threading.Event()), client, steps.append
    )
    release = app_update.find_update(client, refresh=True, current=VERSION)
    staged = updater.prepare(release, lambda percentage: None)
    if break_download:
        staged.write_bytes(b"This is not an executable")
    instances.reserve()
    imported = []
    sys.addaudithook(lambda event, args: imported.append(args[0]) if event == "import" else None)
    try:
        updater.replace(staged, release.version)
    except app_update.UpdateError as exc:
        during = list(imported)
        # The executable has its name again, so it can import from its own file.
        import wave
        instances.reserve()
        note("outcome", restored=True, imported=during, steps=steps, message=str(exc),
             module=wave.__name__, executable=str(app_update.current_executable()))
    else:
        note("outcome", restored=False, imported=imported, steps=steps)


def after_update(result):
    instances = app_update.Instances()
    instances.enter(use_gate=False)
    note("opened", version=VERSION, pid=os.getpid(), known=instances.known)
    if VERSION == "9.0.2":
        sys.exit(3)
    if VERSION == "9.0.3":
        time.sleep(600)
    app_update.write_result(result, VERSION)
    app_update.clean(app_update.current_executable(), instances, threading.Event())
    note("cleaned", version=VERSION)


def normal_start():
    try:
        app_update.Instances().enter()
    except app_update.StartError as exc:
        note("start", refused=str(exc))
    else:
        note("start", refused="")


platforms.release_library_path()
try:
    if sys.argv[1:2] == [app_update.SMOKE_TEST_OPTION]:
        app_update.write_result(Path(sys.argv[2]), VERSION)
    elif sys.argv[1:2] == [app_update.AFTER_UPDATE_OPTION]:
        after_update(Path(sys.argv[2]))
    elif sys.argv[1:]:
        update(sys.argv[1], sys.argv[2] == "break")
    else:
        normal_start()
except Exception:
    note("error", version=VERSION, detail=traceback.format_exc())
    sys.exit(1)
'''


def build(folder: Path, version: str) -> Path:
    """Build the small executable of one version, in its own folders."""
    work = folder / version
    work.mkdir()
    program = work / "small_updater.py"
    program.write_text(PROGRAM, encoding="utf-8")
    data = work / "small-version.txt"
    data.write_text(version, encoding="utf-8")
    subprocess.run(
        [
            *(sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed"),
            *("--log-level", "WARN", "--name", version, "--copy-metadata"),
            *("youtube-smart-downloader", "--hidden-import", "wave"),
            *("--add-data", f"{data}{os.pathsep}.", "--distpath", str(folder / "built")),
            *("--workpath", str(work / "work"), "--specpath", str(work)),
            str(program),
        ],
        check=True,
    )
    return folder / "built" / f"{version}{SUFFIX}"


def published(executable: Path) -> Path:
    """Return what a release has for an executable: on Linux, a package with it."""
    if ON_WINDOWS:
        return executable
    package = executable.with_name(f"{executable.name}.tar.gz")
    with tarfile.open(package, "w:gz") as archive:
        archive.add(executable, f"{package_folder('linux')}/{platforms.APPLICATION_FOLDER}")
    return package


def packaged_executable(package: Path) -> bytes:
    """Read the executable of the package for Linux, or the one of Windows."""
    if ON_WINDOWS:
        return package.read_bytes()
    with tarfile.open(package) as archive:
        stream = archive.extractfile(f"{package_folder('linux')}/{platforms.APPLICATION_FOLDER}")
        assert stream is not None
        return stream.read()


def is_running(process_id: int) -> bool:
    """Tell whether a process of the new version is still running."""
    if not ON_WINDOWS:
        try:
            status = Path(f"/proc/{process_id}/stat").read_text(encoding="utf-8")
        except OSError:
            return False
        # A process that has ended can still be listed, as a zombie.
        return status.rpartition(")")[2].split()[0] != "Z"
    listed = subprocess.run(
        ["tasklist", "/FI", f"PID eq {process_id}", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return f'"{process_id}"' in listed


def stop_application(executable: Path) -> None:
    """Stop every process of an executable, whose name is not the one of any other program."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/IM", executable.name], check=False)
        return
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            if (folder / "exe").resolve() == executable:
                os.kill(int(folder.name), signal.SIGKILL)
        except OSError:
            pass  # It has ended, or it belongs to another user.


class Scenario:
    """One update in its own folder, with its own preferences."""

    def __init__(self, folder: Path, name: str, old: Path) -> None:
        # On Linux, it has a dot but no extension.
        self.name = f"Small updater 0.0-{name}{SUFFIX}"
        self.folder = folder / name / "application"
        self.notes = folder / name / "notes"
        self.folder.mkdir(parents=True)
        self.notes.mkdir()
        self.executable = self.folder / self.name
        self.old = old.read_bytes()
        self.executable.write_bytes(self.old)
        self.executable.chmod(EXECUTABLE_MODE)
        self.opened = self.executable
        settings = folder / name / "roaming/YouTubeSmartDownloader/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text('{"check_for_updates": false}', encoding="utf-8")
        self.environment = {
            **os.environ,
            "APPDATA": str(folder / name / "roaming"),
            "LOCALAPPDATA": str(folder / name / "local"),
            "XDG_CONFIG_HOME": str(folder / name / "roaming"),
            "XDG_CACHE_HOME": str(folder / name / "roaming"),
            "XDG_DATA_HOME": str(folder / name / "local"),
            "SMALL_UPDATER_NOTES": str(self.notes),
            "SMALL_UPDATER_SECONDS": str(SMALL_CONFIRMATION_SECONDS),
        }

    def start(self, *arguments: str) -> "subprocess.Popen[bytes]":
        """Open the executable."""
        return subprocess.Popen([str(self.opened), *arguments], env=self.environment)

    def note(self, name: str) -> dict[str, object]:
        """Wait for a note of the small executables."""
        path = self.notes / f"{name}.json"
        deadline = time.monotonic() + STEP_TIMEOUT_SECONDS
        while not path.exists():
            error = self.notes / "error.json"
            if error.exists():
                raise SystemExit(json.loads(error.read_text(encoding="utf-8"))["detail"])
            if time.monotonic() > deadline:
                raise SystemExit(f'The note "{name}" was not written: {self.files()}')
            time.sleep(POLL_SECONDS)
        result: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
        return result

    def files(self) -> list[str]:
        """List the folder of the application."""
        return sorted(path.name for path in self.folder.iterdir())

    def check_files(self, expected: bytes) -> None:
        """Require only the expected executable, under the original name."""
        deadline = time.monotonic() + END_TIMEOUT_SECONDS
        while self.files() != [self.name] and time.monotonic() < deadline:
            time.sleep(POLL_SECONDS)
        if self.files() != [self.name] or self.executable.read_bytes() != expected:
            raise SystemExit(f"Unexpected files after the update: {self.files()}")
        self.check_permissions()

    def check_permissions(self) -> None:
        """Require the permissions of the first executable."""
        mode = stat.S_IMODE(self.executable.stat().st_mode)
        check(ON_WINDOWS or mode == EXECUTABLE_MODE, f"Its permissions are {mode:o}")


def check(condition: bool, message: object) -> None:
    """Exit with an error if something is not as expected."""
    if not condition:
        raise SystemExit(f"Failed: {message}")


def check_success(folder: Path, old: Path, new: Path) -> None:
    """A correct version replaces the earlier one, which ends and is deleted."""
    scenario = Scenario(folder, "correct", old)
    if not ON_WINDOWS:
        # Opened through a link in another folder, which has to open the new version later.
        scenario.opened = scenario.folder.with_name("link")
        scenario.opened.symlink_to(scenario.executable)
    with ReleaseServer(published(new), CONFIRMS) as server:
        process = scenario.start(server.origin, "correct")
        outcome = scenario.note("outcome")
        process.wait(END_TIMEOUT_SECONDS)
    check(outcome["restored"] is False and outcome["imported"] == [], outcome)
    opened = scenario.note("opened")
    check(opened["version"] == CONFIRMS and opened["known"] is True, opened)
    scenario.note("cleaned")
    scenario.check_files(new.read_bytes())
    check(scenario.opened.resolve() == scenario.executable, "the link was replaced")


def check_restoration(folder: Path, old: Path, new: Path, version: str, mode: str) -> None:
    """A version that does not open leaves the earlier one working under its name."""
    scenario = Scenario(folder, f"{mode}-{version}", old)
    with ReleaseServer(published(new), version) as server:
        process = scenario.start(server.origin, mode)
        if version == STAYS:
            opened = scenario.note("opened")
            # The original name is now the new version. It must not open during the update.
            scenario.start().wait(END_TIMEOUT_SECONDS)
            check("being updated" in str(scenario.note("start")["refused"]), "opened twice")
        outcome = scenario.note("outcome")
        process.wait(END_TIMEOUT_SECONDS)
    check(outcome["restored"] is True and outcome["imported"] == [], outcome)
    check(outcome["module"] == "wave", outcome)
    check(Path(str(outcome["executable"])).name == scenario.name, outcome)
    if version == STAYS:
        check(not is_running(int(str(opened["pid"]))), "the new version was not stopped")
    scenario.check_files(old.read_bytes())


def check_application(folder: Path, old: Path, application: Path) -> None:
    """The packaged application fulfils the contract with the version that starts it."""
    scenario = Scenario(folder, "application", old)
    with ReleaseServer(application, __version__) as server:
        process = scenario.start(server.origin, "correct")
        try:
            outcome = scenario.note("outcome")
        finally:
            stop_application(scenario.executable)
        process.wait(END_TIMEOUT_SECONDS)
    check(outcome["restored"] is False and outcome["imported"] == [], outcome)
    check(scenario.executable.read_bytes() == packaged_executable(application), scenario.files())
    scenario.check_permissions()


def main() -> None:
    """Exit with an error if an update or a restoration does not work."""
    system = platforms.system()
    if system == "macos":
        raise SystemExit("The application does not replace itself on macOS")
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=root / "dist")
    name = (
        f"{platforms.APPLICATION_FOLDER}.exe"
        if ON_WINDOWS
        else PACKAGES[system].format(version=__version__)
    )
    application = parser.parse_args().directory.resolve() / name
    with tempfile.TemporaryDirectory(prefix="ytsd-check-update-", ignore_cleanup_errors=True) as t:
        folder = Path(t).resolve()
        with ThreadPoolExecutor() as pool:
            old, confirms, ends, stays = pool.map(
                lambda version: build(folder, version), (OLD_VERSION, CONFIRMS, ENDS, STAYS)
            )
            scenarios = [
                pool.submit(check_success, folder, old, confirms),
                pool.submit(check_restoration, folder, old, ends, ENDS, "correct"),
                pool.submit(check_restoration, folder, old, stays, STAYS, "correct"),
                pool.submit(check_restoration, folder, old, confirms, CONFIRMS, "break"),
                pool.submit(check_application, folder, old, application),
            ]
            for scenario in scenarios:
                scenario.result()
    print("OK: packaged executables replace themselves, and recover if the new one fails.")


if __name__ == "__main__":
    main()
