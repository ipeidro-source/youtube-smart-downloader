"""Extract the package as a user does, check what it contains and start the application."""

import argparse
import json
import os
import plistlib
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path
from zipfile import ZipFile

from build_application import DOCUMENTS, NAME, RESULTS, ROOT
from package_release import PACKAGES, package_folder
from PyInstaller.archive.readers import CArchiveReader

from youtube_smart_downloader import platforms
from youtube_smart_downloader.app_update import ORIGIN_FILE, SMOKE_TEST_OPTION, reports_version
from youtube_smart_downloader.processes import Cancelled, ProcessRunner
from youtube_smart_downloader.release_metadata import ReleaseMetadata, load_release_metadata

START_SECONDS = 60
POLL_SECONDS = 0.1
USER_LIBRARIES = "/user/libraries"
"""Library path that the user could have defined. It does not need to exist."""

# It stands in for yt-dlp, and writes down where it would look for libraries.
RECORDER = """
import ctypes, json, os, pathlib, sys
folder = ""
if sys.platform == "win32":
    buffer = ctypes.create_unicode_buffer(32768)
    ctypes.windll.kernel32.GetDllDirectoryW(len(buffer), buffer)
    folder = buffer.value
names = ("LD_LIBRARY_PATH", "LD_LIBRARY_PATH_ORIG", "DYLD_LIBRARY_PATH")
found = {name: os.environ[name] for name in names if name in os.environ}
result = pathlib.Path(sys.argv[1])
partial = result.with_suffix(".partial")
partial.write_text(json.dumps({"folder": folder, "variables": found}), encoding="utf-8")
partial.replace(result)
print("2026.01.01")
"""


def check(condition: bool, message: str) -> None:
    """Exit with an error if something is not as expected."""
    if not condition:
        raise SystemExit(f"Failed: {message}")


def extract(package: Path, folder: Path) -> None:
    """Extract the package like the programs of each system."""
    if platforms.system() == "macos":
        subprocess.run(["ditto", "-x", "-k", str(package), str(folder)], check=True)
    elif package.suffix == ".zip":
        with ZipFile(package) as archive:
            archive.extractall(folder)
    else:
        with tarfile.open(package) as archive:
            archive.extractall(folder, filter="data")


def embedded_files(application: Path) -> dict[str, bytes]:
    """Return the documents inside the application, and the file of a test one."""
    if application.is_dir():
        resources = application / "Contents/Resources"
        files = {p.relative_to(resources).as_posix(): p for p in resources.rglob("*")}
        return {
            name: path.read_bytes()
            for name, path in files.items()
            if name.startswith("release-docs/") or path.name == ORIGIN_FILE
        }
    archive = CArchiveReader(str(application))
    names = {key.replace("\\", "/"): key for key in archive.toc}
    return {
        name: archive.extract(key)
        for name, key in names.items()
        if name.startswith("release-docs/") or Path(name).name == ORIGIN_FILE
    }


def check_windows_identity(executable: Path, expected: ReleaseMetadata) -> None:
    """Read the properties of the executable without running it."""
    import pefile

    strings: dict[str, str] = {}
    with pefile.PE(str(executable)) as image:
        for group in getattr(image, "FileInfo", []):
            for entry in group:
                for table in getattr(entry, "StringTable", []):
                    strings.update(
                        {k.decode("utf-8"): v.decode("utf-8") for k, v in table.entries.items()}
                    )
        for key, value in expected.strings.items():
            check(strings.get(key) == value, f"{key} is {strings.get(key)!r}, not {value!r}")
        fixed = image.VS_FIXEDFILEINFO[0]
        major, minor, patch, revision = expected.version_tuple
        for prefix in ("File", "Product"):
            check(
                getattr(fixed, f"{prefix}VersionMS") == (major << 16) | minor
                and getattr(fixed, f"{prefix}VersionLS") == (patch << 16) | revision,
                f"Invalid fixed {prefix} version",
            )


def check_macos_identity(application: Path, expected: ReleaseMetadata) -> None:
    """Check the version and the ad hoc signature, which depends on links and permissions."""
    with (application / "Contents/Info.plist").open("rb") as stream:
        properties = plistlib.load(stream)
    version = properties["CFBundleShortVersionString"]
    check(version == expected.version, f"The version of the application is {version}")
    command = ["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(application)]
    subprocess.run(command, check=True)


def run_application(
    command: list[str], environment: dict[str, str], result: Path | None = None
) -> None:
    """Run the application until it ends or until it writes the result.

    Raises:
        SystemExit: It did not do it in time.
    """
    event = threading.Event()
    deadline = time.monotonic() + START_SECONDS

    def watch() -> None:
        while time.monotonic() < deadline and not (result and result.exists()):
            if event.wait(POLL_SECONDS):
                return
        event.set()

    previous = dict(os.environ)
    os.environ.update(environment)
    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        ProcessRunner(event).run(command)
    except Cancelled:
        # Stopping the application is the normal end if its result is there.
        check(bool(result and result.exists()), f"It did not finish in {START_SECONDS} seconds")
    finally:
        event.set()
        watcher.join()
        os.environ.clear()
        os.environ.update(previous)


def check_startup(executable: Path, version: str, folder: Path) -> None:
    """Open the real window of the packaged application, without dialogs."""
    result = folder / "startup.json"
    run_application([str(executable), SMOKE_TEST_OPTION, str(result)], {})
    check(reports_version(result, version), "It did not confirm its window and its version")


def check_external_program(executable: Path, folder: Path) -> None:
    """Check what an external program receives, with a false yt-dlp that is first in PATH."""
    tools = folder / "tools"
    tools.mkdir()
    recorder, result = folder / "recorder.py", folder / "libraries.json"
    recorder.write_text(RECORDER, encoding="utf-8")
    command = f'"{sys.executable}" "{recorder}" "{result}"'
    if platforms.on_windows():
        (tools / "yt-dlp.cmd").write_text(f"@{command}\n", encoding="utf-8")
    else:
        program = tools / "yt-dlp"
        program.write_text(f"#!/bin/sh\nexec {command}\n", encoding="utf-8")
        program.chmod(0o755)
    (folder / "user").mkdir()
    user = str(folder / "user")
    # Its own preferences, so that it uses the tool in PATH and changes nothing of the user.
    environment = {
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        **dict.fromkeys(("HOME", "APPDATA", "LOCALAPPDATA"), user),
        **dict.fromkeys(("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"), user),
        # A stopped application cannot delete what it extracts here.
        **dict.fromkeys(("TMPDIR", "TEMP", "TMP"), user),
    }
    expected = {"LD_LIBRARY_PATH": USER_LIBRARIES} if platforms.system() == "linux" else {}
    run_application([str(executable)], environment | expected, result)
    found = json.loads(result.read_text(encoding="utf-8"))
    check(found == {"folder": "", "variables": expected}, f"External programs receive {found}")


def main() -> None:
    """Exit with an error if the package of the distribution directory is not correct."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "dist")
    directory = parser.parse_args().directory.resolve()
    metadata = load_release_metadata(ROOT)
    system = platforms.system()
    package = directory / PACKAGES[system].format(version=metadata.version)
    # Windows can keep the executable in use for a moment after stopping it.
    with tempfile.TemporaryDirectory(prefix="ytsd-check-", ignore_cleanup_errors=True) as name:
        folder = Path(name).resolve()
        extract(package, folder / "extracted")
        content = folder / "extracted" / package_folder(system)
        application = content / RESULTS[system]
        names = {path.name for path in content.iterdir()}
        check(names == {application.name, *DOCUMENTS}, f"It contains {sorted(names)}")
        documents = {f"release-docs/{n}": (content / n).read_bytes() for n in DOCUMENTS}
        check(all(documents.values()), "A document is empty")
        check(
            embedded_files(application) == documents,
            "The embedded documents are different, or it does not look for updates on GitHub",
        )
        executable = application
        if system == "windows":
            published = directory / RESULTS[system]
            check(published.read_bytes() == application.read_bytes(), "There are two executables")
            check_windows_identity(application, metadata)
        elif system == "macos":
            check_macos_identity(application, metadata)
            executable = application / "Contents/MacOS" / NAME
        check_startup(executable, metadata.version, folder)
        check_external_program(executable, folder)
    print(f"OK: {package.name} has its documents, starts and keeps its libraries for itself.")


if __name__ == "__main__":
    main()
