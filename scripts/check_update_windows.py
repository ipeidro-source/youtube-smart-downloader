"""Check on Windows that packaged executables can replace themselves and recover.

It builds small one-file executables that use the real app_update module. They are temporary
and never published.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from serve_update import ReleaseServer

from youtube_smart_downloader import __version__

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

from youtube_smart_downloader import app_update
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
    return folder / "built" / f"{version}.exe"


def is_running(process_id: int) -> bool:
    """Tell whether a process of the new version is still running."""
    listed = subprocess.run(
        ["tasklist", "/FI", f"PID eq {process_id}", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return f'"{process_id}"' in listed


class Scenario:
    """One update in its own folder, with its own preferences."""

    def __init__(self, folder: Path, name: str, old: Path) -> None:
        self.name = f"Small updater {name}.exe"
        self.folder = folder / name / "application"
        self.notes = folder / name / "notes"
        self.folder.mkdir(parents=True)
        self.notes.mkdir()
        self.executable = self.folder / self.name
        self.old = old.read_bytes()
        self.executable.write_bytes(self.old)
        settings = folder / name / "roaming/YouTubeSmartDownloader/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text('{"check_for_updates": false}', encoding="utf-8")
        self.environment = {
            **os.environ,
            "APPDATA": str(folder / name / "roaming"),
            "LOCALAPPDATA": str(folder / name / "local"),
            "SMALL_UPDATER_NOTES": str(self.notes),
            "SMALL_UPDATER_SECONDS": str(SMALL_CONFIRMATION_SECONDS),
        }

    def start(self, *arguments: str) -> "subprocess.Popen[bytes]":
        """Open the executable."""
        return subprocess.Popen([str(self.executable), *arguments], env=self.environment)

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


def check(condition: bool, message: object) -> None:
    """Exit with an error if something is not as expected."""
    if not condition:
        raise SystemExit(f"Failed: {message}")


def check_success(folder: Path, old: Path, new: Path) -> None:
    """A correct version replaces the earlier one, which ends and is deleted."""
    scenario = Scenario(folder, "correct", old)
    with ReleaseServer(new, CONFIRMS) as server:
        process = scenario.start(server.origin, "correct")
        outcome = scenario.note("outcome")
        process.wait(END_TIMEOUT_SECONDS)
    check(outcome["restored"] is False and outcome["imported"] == [], outcome)
    opened = scenario.note("opened")
    check(opened["version"] == CONFIRMS and opened["known"] is True, opened)
    scenario.note("cleaned")
    scenario.check_files(new.read_bytes())


def check_restoration(folder: Path, old: Path, new: Path, version: str, mode: str) -> None:
    """A version that does not open leaves the earlier one working under its name."""
    scenario = Scenario(folder, f"{mode}-{version}", old)
    with ReleaseServer(new, version) as server:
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
            # It is the only program with this name; the earlier one is ending.
            subprocess.run(["taskkill", "/F", "/T", "/IM", scenario.name], check=False)
        process.wait(END_TIMEOUT_SECONDS)
    check(outcome["restored"] is False and outcome["imported"] == [], outcome)
    check(scenario.executable.read_bytes() == application.read_bytes(), scenario.files())


def main() -> None:
    """Exit with an error if an update or a restoration does not work."""
    if os.name != "nt":
        raise SystemExit("The update can only be checked on Windows")
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, default=root / "dist/YouTubeSmartDownloader.exe")
    application = parser.parse_args().executable.resolve()
    with tempfile.TemporaryDirectory(prefix="ytsd-check-update-", ignore_cleanup_errors=True) as t:
        folder = Path(t)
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
