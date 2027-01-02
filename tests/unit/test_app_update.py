"""Update of the executable with a local server and synthetic files, without packaging it."""

import errno
import hashlib
import io
import itertools
import json
import os
import stat
import subprocess
import sys
import tarfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from test_managed_tools import FakeGitHub, entry, github

from youtube_smart_downloader import app_update, managed_tools, platforms
from youtube_smart_downloader.app_update import (
    INSTANCES,
    Instances,
    RestoreError,
    StartError,
    UpdateError,
    Updater,
    clean,
    current_executable,
    find_update,
    leftovers,
    previous_path,
    release_client,
    release_page,
    reports_version,
    write_result,
)
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.processes import Cancelled, ProcessRunner
from youtube_smart_downloader.settings import config_file
from youtube_smart_downloader.tool_releases import (
    APPLICATION_DISTRIBUTION,
    ManagedError,
    Release,
    ReleaseClient,
)

__all__ = ["github"]

FILES: dict[System, str] = {
    "windows": "YouTubeSmartDownloader.exe",
    "linux": "YouTubeSmartDownloader-{}-Linux-x64.tar.gz",
    "macos": "YouTubeSmartDownloader-{}-macOS-arm64-preview.zip",
}
SUMS = "SHA256SUMS.txt"
MEMBER = "YouTubeSmartDownloader/YouTubeSmartDownloader"
NEW = Release("stable", "0.9.1", APPLICATION_DISTRIBUTION)
OLD_CONTENT, NEW_CONTENT = b"the installed version", b"the new version"


def release_files(tag: str) -> list[str]:
    """Everything that a release has, for the three systems."""
    return [*(name.format(tag.removeprefix("v")) for name in FILES.values()), SUMS]


def app_entry(tag: str, missing: str = "", **values: Any) -> dict[str, object]:
    files = [name for name in release_files(tag) if name != missing]
    return {**entry(tag, files, days=0), "immutable": True, **values}


def use(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, system: System) -> None:
    """Use the files, names and texts of a system on any other."""
    monkeypatch.setattr(platforms, "system", lambda: system)
    for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path / "user"))


@pytest.fixture(params=["windows", "linux"])
def system(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    github: FakeGitHub,
    tmp_path: Path,
) -> System:
    """The systems whose executable replaces itself. All the cases run for both."""
    result: System = request.param
    use(monkeypatch, tmp_path, result)
    return result


def executable_name(name: str) -> str:
    return name + (".exe" if platforms.on_windows() else "")


def package(entries: dict[str, bytes | tuple[bytes, str]]) -> bytes:
    """A package for Linux; an entry can be the type and target of a link."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as target:
        for name, content in entries.items():
            member = tarfile.TarInfo(name)
            # The permissions of the package are not used.
            member.mode = 0o4666
            if isinstance(content, tuple):
                member.type, member.linkname = content
                target.addfile(member)
            else:
                member.size = len(content)
                target.addfile(member, io.BytesIO(content))
    return data.getvalue()


@pytest.fixture(autouse=True)
def short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, seconds in {
        "FILE_RETRY_SECONDS": 0.3,
        "GATE_SECONDS": 0.2,
        "CLEANING_SECONDS": 0.4,
        "CONFIRMATION_SECONDS": 20.0,
        "_POLL_SECONDS": 0.02,
        "_CLEANING_POLL_SECONDS": 0.05,
    }.items():
        monkeypatch.setattr(app_update, name, seconds)


@pytest.fixture(autouse=True)
def locks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows tells apart two instances of one process. The other systems imitate it here.

    The real locks are tested below with several processes, in every system.
    """
    if sys.platform == "win32":
        return
    owners: dict[int, int] = {}

    def lock(file: int, offset: int) -> bool:
        os.fstat(file)
        owner = owners.get(offset)
        if owner is not None:
            try:
                os.fstat(owner)
                return False
            except OSError:
                pass  # Its file was closed, so the lock no longer exists.
        owners[offset] = file
        return True

    monkeypatch.setattr(app_update, "_lock", lock)
    monkeypatch.setattr(app_update, "_unlock", lambda _file, offset: owners.pop(offset, None))


@pytest.fixture
def open_instances(system: System) -> Iterator[Callable[[], Instances]]:
    created: list[Instances] = []

    def create() -> Instances:
        created.append(Instances())
        return created[-1]

    yield create
    for instances in created:
        instances.leave()


@pytest.fixture
def client(github: FakeGitHub, system: System) -> ReleaseClient:
    return ReleaseClient(
        lambda: None,
        base=github.base,
        api=github.base + "/api",
        origins=frozenset({github.base}),
    )


# Discovery


def test_highest_version_is_offered_at_once(
    client: ReleaseClient, github: FakeGitHub, tmp_path: Path, system: System
) -> None:
    github.releases = [app_entry("v0.9.1"), app_entry("v0.10.0"), app_entry("v0.9.2")]
    found = find_update(client, current="0.9.0", cache_path=tmp_path / "cache.json")
    assert found is not None
    assert (found.version, found.tag, found.file) == (
        "0.10.0",
        "v0.10.0",
        FILES[system].format("0.10.0"),
    )
    assert found.size == 23_000_000
    assert "/repos/ipeidro-source/youtube-smart-downloader/releases" in github.requests[0]
    assert release_page(found).endswith("youtube-smart-downloader/releases/tag/v0.10.0")


@pytest.mark.parametrize(
    "release",
    [
        app_entry("v0.9.0"),
        app_entry("v0.8.9"),
        app_entry("v0.9.1", draft=True),
        app_entry("v0.9.1", prerelease=True),
        app_entry("v0.9.1", immutable=False),
        entry("v0.9.1", release_files("v0.9.1")),
        app_entry("0.9.1"),
        app_entry("v0.9.1-rc1"),
        app_entry("v0.9"),
        app_entry("v0.9.1", missing=SUMS),
    ],
)
def test_nothing_else_is_offered(
    client: ReleaseClient, github: FakeGitHub, tmp_path: Path, release: dict[str, object]
) -> None:
    github.releases = [release]
    assert find_update(client, current="0.9.0", cache_path=tmp_path / "cache.json") is None


@pytest.mark.parametrize("name", list(FILES))
def test_version_without_the_file_of_this_system_is_not_announced(
    client: ReleaseClient,
    github: FakeGitHub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: System,
) -> None:
    for own in FILES:
        use(monkeypatch, tmp_path, own)
        github.releases = [
            app_entry("v0.9.1"),
            app_entry("v0.9.2", missing=FILES[name].format("0.9.2")),
        ]
        found = find_update(client, current="0.9.0", cache_path=tmp_path / f"{own}.json")
        assert found is not None
        assert found.version == ("0.9.1" if own == name else "0.9.2")
        assert found.file == FILES[own].format(found.version)


@pytest.mark.parametrize(
    "frozen,name,machine,looks,replaces",
    [
        (False, "windows", "AMD64", False, False),
        (False, "linux", "x86_64", False, False),
        (True, "windows", "AMD64", True, True),
        (True, "windows", "ARM64", True, True),
        (True, "linux", "x86_64", True, True),
        (True, "linux", "aarch64", False, False),
        (True, "macos", "arm64", True, False),
        (True, "macos", "x86_64", False, False),
    ],
)
def test_who_looks_for_versions_and_who_replaces_itself(
    monkeypatch: pytest.MonkeyPatch,
    frozen: bool,
    name: System,
    machine: str,
    looks: bool,
    replaces: bool,
) -> None:
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(platforms, "system", lambda: name)
    monkeypatch.setattr("platform.machine", lambda: machine)
    assert app_update.can_look_for_versions() is looks
    assert app_update.can_replace_itself() is replaces


def test_answer_is_reused_until_the_user_asks_again(
    client: ReleaseClient, github: FakeGitHub, tmp_path: Path
) -> None:
    cache = tmp_path / "cache.json"
    github.releases = [app_entry("v0.9.1")]
    assert find_update(client, current="0.9.0", cache_path=cache) == NEW
    github.releases = []
    assert find_update(client, current="0.9.0", cache_path=cache) == NEW
    # After updating, the same answer has nothing newer.
    assert find_update(client, current="0.9.1", cache_path=cache) is None
    assert len(github.requests) == 1
    assert find_update(client, refresh=True, current="0.9.0", cache_path=cache) is None
    assert len(github.requests) == 2


def test_only_a_test_executable_changes_the_origin(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert release_client(lambda: None).api == "https://api.github.com"
    (tmp_path / app_update.ORIGIN_FILE).write_text("http://127.0.0.1:1\n", encoding="utf-8")
    local = release_client(lambda: None)
    assert local.api == local.base == "http://127.0.0.1:1"


# Contract


def test_result_of_the_contract(tmp_path: Path) -> None:
    path = tmp_path / "started.json"
    write_result(path, "1.2.3")
    assert json.loads(path.read_text(encoding="utf-8")) == {"status": "ok", "version": "1.2.3"}
    assert [item.name for item in tmp_path.iterdir()] == ["started.json"]
    assert reports_version(path, "1.2.3") and not reports_version(path, "1.2.4")


@pytest.mark.parametrize(
    "content", ["", "{", "[]", '{"version": "1.2.3"}', '{"status": "failed", "version": "1.2.3"}']
)
def test_other_content_is_not_valid(tmp_path: Path, content: str) -> None:
    path = tmp_path / "started.json"
    assert not reports_version(path, "1.2.3")
    path.write_text(content, encoding="utf-8")
    assert not reports_version(path, "1.2.3")


def test_unknown_fields_are_ignored(tmp_path: Path) -> None:
    path = tmp_path / "started.json"
    path.write_text('{"status": "ok", "version": "1.2.3", "new": 1}', encoding="utf-8")
    assert reports_version(path, "1.2.3")


# Other instances


def test_another_window_prevents_the_update(open_instances: Callable[[], Instances]) -> None:
    first, second = open_instances(), open_instances()
    first.enter()
    assert first.path.stat().st_size == INSTANCES + 1
    first.reserve()
    first.open_gate()
    second.enter()
    with pytest.raises(UpdateError, match="Close the other windows") as failure:
        first.reserve()
    assert not failure.value.offer_page
    # The failed attempt leaves the gate open, and the end of the other one allows the update.
    second.leave()
    first.reserve()


def test_nobody_starts_during_the_replacement_except_the_new_version(
    open_instances: Callable[[], Instances],
) -> None:
    updating, opened, new = open_instances(), open_instances(), open_instances()
    updating.enter()
    updating.reserve()
    with pytest.raises(StartError, match="is being updated"):
        opened.enter()
    new.enter(use_gate=False)
    assert new.known
    # The end of the earlier process releases both the gate and its place.
    updating.leave()
    new.reserve()


def test_a_closed_gate_is_waited_for(
    open_instances: Callable[[], Instances], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_update, "GATE_SECONDS", 5.0)
    first, second = open_instances(), open_instances()
    first.enter()
    first.reserve()
    timer = threading.Timer(0.2, first.open_gate)
    timer.start()
    second.enter()
    timer.join()
    assert second.known


def test_there_is_a_limit_of_windows(
    open_instances: Callable[[], Instances], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_update, "INSTANCES", 2)
    windows = [open_instances() for _ in range(3)]
    windows[0].enter()
    windows[1].enter()
    with pytest.raises(StartError, match="Too many windows"):
        windows[2].enter()


def test_unusable_file_allows_working_but_not_updating(tmp_path: Path) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("", encoding="utf-8")
    instances = Instances(blocked / "instances.lock")
    instances.enter()
    assert not instances.known
    with pytest.raises(UpdateError, match="could not check") as failure:
        instances.reserve()
    assert failure.value.offer_page


# The real locks, which on Linux belong to the process

INSTANCE = """
import subprocess, sys
from pathlib import Path
from youtube_smart_downloader import app_update

app_update.GATE_SECONDS = 0.2
instances = app_update.Instances(Path(sys.argv[1]))
steps = {
    "enter": instances.enter,
    "enter after update": lambda: instances.enter(use_gate=False),
    "reserve": lambda: instances.reserve(app_update.GATE_SECONDS),
    "open gate": instances.open_gate,
    # The children of the process neither keep its locks nor release them.
    "run": lambda: subprocess.run([sys.executable, "-c", ""], check=True),
}
for line in sys.stdin:
    try:
        steps[line.strip()]()
        print("known" if instances.known else "unknown", flush=True)
    except (app_update.StartError, app_update.UpdateError) as exc:
        print(exc, flush=True)
"""


class RealInstance:
    """A process of the application with its own place."""

    def __init__(self, path: Path) -> None:
        self.process = subprocess.Popen(
            [sys.executable, "-c", INSTANCE, str(path)],
            env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def do(self, step: str) -> str:
        assert self.process.stdin is not None and self.process.stdout is not None
        self.process.stdin.write(step + "\n")
        self.process.stdin.flush()
        return self.process.stdout.readline().strip()

    def end(self) -> None:
        """End it suddenly, so only the system can release its locks."""
        self.process.kill()
        self.process.communicate()


@pytest.fixture
def start_instance(tmp_path: Path) -> Iterator[Callable[[], RealInstance]]:
    created: list[RealInstance] = []

    def start() -> RealInstance:
        created.append(RealInstance(tmp_path / "data/instances.lock"))
        return created[-1]

    yield start
    for instance in created:
        if instance.process.returncode is None:
            instance.end()


def test_processes_see_each_other_until_they_end(
    start_instance: Callable[[], RealInstance],
) -> None:
    first, second = start_instance(), start_instance()
    assert first.do("enter") == "known"
    assert first.do("reserve") == "known" and first.do("open gate") == "known"
    assert second.do("enter") == "known"
    assert "Another window" in first.do("reserve")
    # Looking at the places of the others does not release them.
    assert "Another window" in first.do("reserve")
    assert second.do("run") == "known"
    assert "Another window" in first.do("reserve")
    second.end()
    assert first.do("reserve") == "known"


def test_gate_is_closed_for_other_processes_until_the_earlier_version_ends(
    start_instance: Callable[[], RealInstance],
) -> None:
    earlier, opened, new = start_instance(), start_instance(), start_instance()
    assert earlier.do("enter") == "known" and earlier.do("reserve") == "known"
    assert "is being updated" in opened.do("enter")
    assert new.do("enter after update") == "known"
    assert "Another window" in new.do("reserve")
    earlier.end()
    assert new.do("reserve") == "known"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other locks")
@pytest.mark.parametrize(
    "code,message",
    [
        (errno.EACCES, "is being updated"),
        (errno.EAGAIN, "is being updated"),
        (errno.ENOLCK, ""),
        (errno.EOPNOTSUPP, ""),
    ],
)
def test_disk_without_locks_is_not_another_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, message: str
) -> None:
    monkeypatch.undo()
    monkeypatch.setattr(app_update, "GATE_SECONDS", 0.0)
    monkeypatch.setattr("fcntl.lockf", Mock(side_effect=OSError(code, "Synthetic")))
    instances = Instances(tmp_path / "instances.lock")
    if message:
        with pytest.raises(StartError, match=message):
            instances.enter()
    else:
        instances.enter()
    assert not instances.known


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has other permissions")
def test_only_the_user_can_open_the_record(open_instances: Callable[[], Instances]) -> None:
    previous = os.umask(0)
    try:
        instances = open_instances()
        instances.enter()
    finally:
        os.umask(previous)
    assert stat.S_IMODE(instances.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(instances.path.parent.stat().st_mode) == 0o755


# Verification


class Program:
    """The installed executable in its folder, and what its new version does."""

    def __init__(self, folder: Path, client: ReleaseClient, instances: Instances) -> None:
        folder.mkdir()
        self.folder = folder
        # Without ".exe", what follows the dot is not an extension.
        self.path = folder / executable_name("My downloader 0.6")
        self.path.write_bytes(OLD_CONTENT)
        self.path.chmod(0o750)
        self.neighbour = folder / executable_name("My downloader 0.ytsd-previous")
        self.neighbour.write_bytes(b"of another executable")
        self.instances = instances
        self.instances.enter()
        self.steps: list[str] = []
        self.runner = Runner()
        self.updater = Updater(
            instances, self.runner, client, self.steps.append, executable=self.path
        )

    def files(self) -> dict[str, bytes]:
        return {p.name: p.read_bytes() for p in self.folder.iterdir() if p != self.neighbour}

    def unchanged(self) -> bool:
        return self.files() == {self.path.name: OLD_CONTENT} and self.neighbour.exists()


class Runner(ProcessRunner):
    """Stand-in for the first run of the downloaded file."""

    def __init__(self) -> None:
        super().__init__(threading.Event())
        self.version = NEW.version
        self.error: Exception | None = None
        self.commands: list[list[str]] = []

    def run(self, command: list[str], **options: Any) -> str:
        self.commands.append(command)
        assert options == {"timeout": 60.0}
        assert Path(command[0]).read_bytes() == NEW_CONTENT and not Path(command[2]).exists()
        if self.error is not None:
            raise self.error
        write_result(Path(command[2]), self.version)
        return ""


@pytest.fixture
def program(
    tmp_path: Path,
    client: ReleaseClient,
    github: FakeGitHub,
    open_instances: Callable[[], Instances],
) -> Program:
    publish(github)
    return Program(tmp_path / "application", client, open_instances())


def publish(github: FakeGitHub, sums: str | None = None, content: bytes | None = None) -> None:
    if content is None:
        content = NEW_CONTENT
        if not platforms.on_windows():
            content = package({MEMBER: NEW_CONTENT, "YouTubeSmartDownloader/LICENSE.txt": b"MIT"})
    digest = hashlib.sha256(content).hexdigest()
    text = f"{digest}  {NEW.file}\n{'1' * 64}  other.zip\n" if sums is None else sums
    github.publish(NEW, content, text)


def test_download_is_verified_and_tested_next_to_the_executable(program: Program) -> None:
    percentages: list[int] = []
    staged = program.updater.prepare(NEW, percentages.append)
    assert staged.parent == program.folder and staged in leftovers(program.path)
    assert program.files() == {program.path.name: OLD_CONTENT, staged.name: NEW_CONTENT}
    assert percentages[-1] == 100
    if sys.platform != "win32" and not platforms.on_windows():
        assert stat.S_IMODE(staged.stat().st_mode) == 0o750
    ((executable, option, result),) = program.runner.commands
    assert (executable, option) == (str(staged), "--smoke-test")
    assert not Path(result).parent.exists()


@pytest.mark.parametrize("sums", ["", "{digest}  {file}\n"])
def test_wrong_checksum_never_runs_the_file(
    program: Program, github: FakeGitHub, sums: str
) -> None:
    publish(github, sums.format(digest="0" * 64, file=NEW.file))
    with pytest.raises(ManagedError, match="checksum"):
        program.updater.prepare(NEW, lambda _: None)
    assert program.runner.commands == [] and program.unchanged()


def test_interrupted_download_is_deleted(program: Program, github: FakeGitHub) -> None:
    github.declared_length = len(NEW_CONTENT) + 10
    with pytest.raises(ManagedError):
        program.updater.prepare(NEW, lambda _: None)
    assert program.unchanged()


def test_oversized_download_is_deleted(program: Program, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_update, "DOWNLOAD_LIMIT_BYTES", 5)
    with pytest.raises(ManagedError, match="larger than expected"):
        program.updater.prepare(NEW, lambda _: None)
    assert program.unchanged()


@pytest.mark.parametrize(
    "error",
    [
        OSError("blocked"),
        RuntimeError("failed"),
        TimeoutError("60 seconds"),
        None,
    ],
)
def test_version_that_does_not_work_is_never_used(
    program: Program, error: Exception | None
) -> None:
    program.runner.error = error
    if error is None:
        program.runner.version = "0.9.0"
    reason = "antivirus may be" if platforms.on_windows() else r"The system may be"
    with pytest.raises(UpdateError, match=f"{reason} blocking it"):
        program.updater.prepare(NEW, lambda _: None)
    assert program.unchanged()


def test_cancelled_download_is_deleted(program: Program) -> None:
    def cancel(_percentage: int) -> None:
        raise Cancelled

    with pytest.raises(Cancelled):
        program.updater.prepare(NEW, cancel)
    assert program.unchanged()


@pytest.mark.parametrize("files_before", [0, 1])
def test_full_disk_is_explained(
    program: Program, monkeypatch: pytest.MonkeyPatch, system: System, files_before: int
) -> None:
    if files_before and system == "windows":
        pytest.skip("The executable is the only file")
    created = itertools.count()

    class FullDisk:
        def __init__(self, stream: Any) -> None:
            self.stream = stream

        def __enter__(self) -> "FullDisk":
            return self

        def __exit__(self, *args: Any) -> None:
            self.stream.close()

        def write(self, _data: bytes) -> None:
            raise OSError(errno.ENOSPC, "No space left on device")

    opened = Path.open
    monkeypatch.setattr(
        Path,
        "open",
        lambda path, mode="r", *args, **kwargs: (
            FullDisk(opened(path, mode))
            if mode == "xb" and next(created) == files_before
            else opened(path, mode, *args, **kwargs)
        ),
    )
    with pytest.raises(UpdateError, match="not enough space"):
        program.updater.prepare(NEW, lambda _: None)
    monkeypatch.undo()
    assert program.unchanged()


def test_folder_without_permission_downloads_nothing(
    program: Program, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(*_args: Any, **_options: Any) -> Any:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(UpdateError, match="cannot write in its own folder") as failure:
        program.updater.prepare(NEW, lambda _: None)
    monkeypatch.undo()
    assert failure.value.offer_page and github.requests == [] and program.unchanged()


def test_other_window_is_checked_before_downloading(
    program: Program, github: FakeGitHub, open_instances: Callable[[], Instances]
) -> None:
    open_instances().enter()
    with pytest.raises(UpdateError, match="Another window"):
        program.updater.prepare(NEW, lambda _: None)
    assert github.requests == [] and program.unchanged()


# Package for Linux


@pytest.fixture
def linux_program(
    tmp_path: Path,
    github: FakeGitHub,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Program]:
    use(monkeypatch, tmp_path, "linux")
    client = ReleaseClient(lambda: None, base=github.base, origins=frozenset({github.base}))
    instances = Instances()
    yield Program(tmp_path / "application", client, instances)
    instances.leave()


@pytest.mark.parametrize(
    "content,reason",
    [
        (package({"YouTubeSmartDownloader/LICENSE.txt": b"MIT"}), "does not contain"),
        (package({"YouTubeSmartDownloader": NEW_CONTENT}), "does not contain"),
        (package({f"other/{MEMBER}": NEW_CONTENT}), "does not contain"),
        (package({MEMBER: (tarfile.SYMTYPE, "/bin/sh")}), "not as a normal file"),
        (package({MEMBER: (tarfile.LNKTYPE, "/bin/sh")}), "not as a normal file"),
        (package({MEMBER: (tarfile.DIRTYPE, "")}), "not as a normal file"),
        (package({"../outside": b"", MEMBER: NEW_CONTENT}), "unsafe path"),
        (package({MEMBER: NEW_CONTENT})[:40], "cannot be read"),
        (NEW_CONTENT, "cannot be read"),
    ],
)
def test_unexpected_package_is_deleted_without_running_anything(
    linux_program: Program, github: FakeGitHub, content: bytes, reason: str
) -> None:
    publish(github, content=content)
    with pytest.raises(ManagedError, match=reason):
        linux_program.updater.prepare(NEW, lambda _: None)
    assert linux_program.runner.commands == [] and linux_program.unchanged()


def test_executable_larger_than_allowed_is_deleted(
    linux_program: Program, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(managed_tools, "UNPACKED_LIMIT_BYTES", len(NEW_CONTENT) - 1)
    publish(github)
    with pytest.raises(ManagedError, match="larger than expected"):
        linux_program.updater.prepare(NEW, lambda _: None)
    assert linux_program.runner.commands == [] and linux_program.unchanged()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no permission to run")
def test_new_version_can_always_be_run_by_the_user(
    linux_program: Program, github: FakeGitHub
) -> None:
    linux_program.path.chmod(0o640)
    publish(github)
    staged = linux_program.updater.prepare(NEW, lambda _: None)
    assert stat.S_IMODE(staged.stat().st_mode) == 0o740


@pytest.mark.skipif(sys.platform == "win32", reason="Windows needs permission to create links")
def test_link_to_the_executable_is_not_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable = tmp_path / "application" / "ytsd"
    executable.parent.mkdir()
    executable.write_bytes(OLD_CONTENT)
    link = tmp_path / "ytsd"
    link.symlink_to("application/ytsd")
    monkeypatch.setattr(sys, "executable", str(link))
    assert current_executable() == executable.resolve()


# Replacement

CONFIRMS = "import sys; sys.path[:0] = {path!r}; from youtube_smart_downloader import app_update; "
CONFIRMS += "from pathlib import Path; app_update.write_result(Path(sys.argv[2]), {version!r})"


def new_version_does(monkeypatch: pytest.MonkeyPatch, code: str) -> list["subprocess.Popen[bytes]"]:
    """Run some code in the place of the new executable."""
    started: list[subprocess.Popen[bytes]] = []

    def start(updater: Updater, result: Path) -> "subprocess.Popen[bytes]":
        assert updater.executable.read_bytes() == NEW_CONTENT
        assert updater.previous.read_bytes() == OLD_CONTENT
        started.append(
            subprocess.Popen(
                [sys.executable, "-c", code, "--after-update", str(result)],
                start_new_session=os.name != "nt",
            )
        )
        return started[-1]

    monkeypatch.setattr(Updater, "_start", start)
    return started


@pytest.fixture
def staged(program: Program) -> Path:
    result = program.updater.prepare(NEW, lambda _: None)
    program.instances.reserve()
    return result


def is_gate_open(open_instances: Callable[[], Instances]) -> bool:
    try:
        open_instances().enter()
    except StartError:
        return False
    return True


def test_confirmed_version_takes_the_name_and_keeps_the_gate_closed(
    program: Program,
    staged: Path,
    monkeypatch: pytest.MonkeyPatch,
    open_instances: Callable[[], Instances],
) -> None:
    previous_path(program.path).write_bytes(b"left by an earlier update")
    (process,) = [new_version_does(monkeypatch, CONFIRMS.format(path=sys.path, version="0.9.1"))]
    program.updater.replace(staged, NEW.version)
    assert process[0].wait(10) == 0
    assert program.files() == {
        program.path.name: NEW_CONTENT,
        executable_name("My downloader 0.6.ytsd-previous"): OLD_CONTENT,
    }
    assert not is_gate_open(open_instances)


@pytest.mark.parametrize(
    "code",
    [
        "raise SystemExit(3)",
        "import time; time.sleep(60)",
        CONFIRMS.format(path=sys.path, version="0.9.0"),
    ],
)
def test_version_that_does_not_confirm_is_stopped_and_replaced(
    program: Program,
    staged: Path,
    monkeypatch: pytest.MonkeyPatch,
    open_instances: Callable[[], Instances],
    code: str,
) -> None:
    monkeypatch.setattr(app_update, "CONFIRMATION_SECONDS", 0.5)
    started = new_version_does(monkeypatch, code)
    with pytest.raises(UpdateError, match="the previous one was restored"):
        program.updater.replace(staged, NEW.version)
    assert started[0].poll() is not None
    assert program.unchanged() and is_gate_open(open_instances)


def test_file_that_cannot_be_executed_is_replaced(program: Program, staged: Path) -> None:
    # It is not a real executable, so the system rejects it.
    with pytest.raises(UpdateError, match="the previous one was restored"):
        program.updater.replace(staged, NEW.version)
    assert program.unchanged()


def test_version_removed_by_the_antivirus_is_restored(
    program: Program, staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def start(updater: Updater, _result: Path) -> Any:
        updater.executable.unlink()
        raise OSError("virus")

    monkeypatch.setattr(Updater, "_start", start)
    with pytest.raises(UpdateError, match="restored"):
        program.updater.replace(staged, NEW.version)
    assert program.unchanged()


def test_restoration_continues_if_the_end_of_the_process_is_unknown(
    program: Program, staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_update, "CONFIRMATION_SECONDS", 0.1)
    (process,) = [new_version_does(monkeypatch, "import time; time.sleep(60)")]
    stop = ProcessRunner.stop_tree

    def uncertain(target: Any) -> None:
        stop(target)
        raise RuntimeError("Could not confirm")

    monkeypatch.setattr(ProcessRunner, "stop_tree", staticmethod(uncertain))
    with pytest.raises(UpdateError, match="restored"):
        program.updater.replace(staged, NEW.version)
    assert process and program.unchanged()


def fail_renames(monkeypatch: pytest.MonkeyPatch, fails: Callable[[Path, Path, int], bool]) -> None:
    """Reject some renamings; they receive the attempt number of each pair of names."""
    rename = Path.rename
    attempts: dict[tuple[str, str], int] = {}

    def controlled(source: Path, target: Path) -> Path:
        key = (source.name, target.name)
        attempts[key] = attempts.get(key, 0) + 1
        if fails(source, target, attempts[key]):
            raise PermissionError(errno.EACCES, "In use")
        return rename(source, target)

    monkeypatch.setattr(Path, "rename", controlled)


@pytest.mark.parametrize("which", ["current", "new"])
def test_failed_renaming_leaves_the_current_version(
    program: Program,
    staged: Path,
    monkeypatch: pytest.MonkeyPatch,
    open_instances: Callable[[], Instances],
    which: str,
) -> None:
    blocked = program.path if which == "current" else staged
    fail_renames(monkeypatch, lambda source, _target, _attempt: source == blocked)
    with pytest.raises(UpdateError, match="could not be replaced"):
        program.updater.replace(staged, NEW.version)
    assert program.unchanged() and is_gate_open(open_instances)


def test_earlier_version_that_cannot_be_deleted_prevents_the_replacement(
    program: Program, staged: Path
) -> None:
    earlier = previous_path(program.path)
    earlier.mkdir()  # A folder with that name cannot be deleted as a file.
    with pytest.raises(UpdateError, match="could not be replaced"):
        program.updater.replace(staged, NEW.version)
    earlier.rmdir()
    assert program.unchanged()


def test_renamings_are_tried_again(
    program: Program, staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_renames(monkeypatch, lambda _source, _target, attempt: attempt < 3)
    new_version_does(monkeypatch, "raise SystemExit(3)")
    with pytest.raises(UpdateError, match="restored"):
        program.updater.replace(staged, NEW.version)
    assert program.unchanged()


@pytest.mark.parametrize("which", ["new", "previous"])
def test_failed_restoration_names_the_files_and_deletes_nothing(
    program: Program,
    staged: Path,
    monkeypatch: pytest.MonkeyPatch,
    open_instances: Callable[[], Instances],
    which: str,
) -> None:
    previous = previous_path(program.path)
    new_version_does(monkeypatch, "raise SystemExit(3)")
    fail_renames(
        monkeypatch,
        lambda source, target, _attempt: (
            (source, target)
            == ((program.path, staged) if which == "new" else (previous, program.path))
        ),
    )
    with pytest.raises(RestoreError) as failure:
        program.updater.replace(staged, NEW.version)
    assert f'"{previous.name}" to "{program.path.name}"' in str(failure.value)
    assert previous.read_bytes() == OLD_CONTENT and is_gate_open(open_instances)


def test_undo_that_fails_is_a_failed_restoration(
    program: Program, staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_renames(monkeypatch, lambda _source, target, _attempt: target == program.path)
    with pytest.raises(RestoreError):
        program.updater.replace(staged, NEW.version)
    assert previous_path(program.path).read_bytes() == OLD_CONTENT


# Cleaning


@pytest.fixture
def leftover_files(program: Program) -> list[Path]:
    files = [
        previous_path(program.path),
        program.folder / executable_name("My downloader 0.6.ytsd-update-0a1b2c3d"),
    ]
    for path in files:
        path.write_bytes(b"left")
    return files


def test_only_the_files_of_this_executable_are_deleted(
    program: Program, leftover_files: list[Path]
) -> None:
    others = [
        program.folder / executable_name(name)
        for name in (
            "My downloader 0.6 (1)",
            "My downloader 0.6.ytsd-update-",
            "My downloader 0.6.ytsd-update-0a1b.txt",
            "My downloader 0x6.ytsd-update-0a1b2c3d",
            "Other.ytsd-update-0a1b2c3d",
        )
    ]
    for path in others:
        path.write_bytes(b"other")
    assert sorted(leftovers(program.path)) == sorted(leftover_files)
    clean(program.path, program.instances, threading.Event())
    assert leftovers(program.path) == []
    assert all(path.exists() for path in (program.path, program.neighbour, *others))


@pytest.mark.parametrize("name,same", [("windows", True), ("linux", False)])
def test_other_letters_are_another_executable_on_linux(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: System, same: bool
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: name)
    other = tmp_path / "DOWNLOADER.ytsd-previous"
    other.write_bytes(b"other")
    assert leftovers(tmp_path / "downloader") == ([other] if same else [])


def test_read_only_executable_can_be_updated_again(
    program: Program, staged: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The replaced version keeps the attribute, and Windows does not delete such a file.
    earlier = previous_path(program.path)
    earlier.write_bytes(b"left by an earlier update")
    earlier.chmod(0o444)
    program.path.chmod(0o444)
    new_version_does(monkeypatch, CONFIRMS.format(path=sys.path, version="0.9.1"))
    program.updater.replace(staged, NEW.version)
    program.instances.open_gate()
    clean(program.path, program.instances, threading.Event())
    assert program.files() == {program.path.name: NEW_CONTENT}


def test_nothing_is_deleted_with_another_window_or_when_it_is_unknown(
    program: Program,
    leftover_files: list[Path],
    open_instances: Callable[[], Instances],
    tmp_path: Path,
) -> None:
    unknown = Instances(tmp_path / "application" / program.path.name / "lock")
    unknown.enter()
    clean(program.path, unknown, threading.Event())
    open_instances().enter()
    clean(program.path, program.instances, threading.Event())
    assert all(path.exists() for path in leftover_files)
    # The gate does not stay closed.
    open_instances().enter()


def test_cleaning_waits_for_the_earlier_process(
    program: Program,
    leftover_files: list[Path],
    open_instances: Callable[[], Instances],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(app_update, "CLEANING_SECONDS", 10.0)
    new = open_instances()
    program.instances.reserve()
    new.enter(use_gate=False)
    timer = threading.Timer(0.2, program.instances.leave)
    timer.start()
    clean(program.path, new, threading.Event())
    timer.join()
    assert leftovers(program.path) == []


def test_cleaning_stops_when_the_window_closes(
    program: Program, leftover_files: list[Path], open_instances: Callable[[], Instances]
) -> None:
    open_instances().enter()
    stop = threading.Event()
    stop.set()
    started = time.monotonic()
    clean(program.path, program.instances, stop)
    assert time.monotonic() - started < 0.3


# The real window, in a process that ends like the application

WINDOW = r"""
import os, subprocess, sys, threading
from pathlib import Path
folder, confirms = Path(sys.argv[1]), sys.argv[2] == "yes"
from youtube_smart_downloader import app as module, app_update
from youtube_smart_downloader.app_update import Instances, Updater
from youtube_smart_downloader.tool_releases import APPLICATION_DISTRIBUTION, Release

module.App._begin_tool_check = lambda self: None
module.App._begin_startup_release_check = lambda self: None
# It would delete the synthetic download.
module.App._window_opened = lambda self: None
def show_error(*args):
    print(args[1])
    window.after(100, window._close)

module.messagebox.showerror = show_error
instances = Instances()
instances.enter()
executable = folder / "application.exe"
executable.write_bytes(b"old")
staged = folder / "application.ytsd-update-1.exe"
staged.write_bytes(b"new")
module.current_executable = app_update.current_executable = lambda: executable
Updater.prepare = lambda self, release, progress: staged
code = "import sys; from pathlib import Path; from youtube_smart_downloader import app_update; "
code += "app_update.write_result(Path(sys.argv[1]), '9.9.9')" if confirms else "sys.exit(3)"
Updater._start = lambda self, result: subprocess.Popen([sys.executable, "-c", code, str(result)])

# Kept open: at the end of the process, nothing else could be opened.
imports = os.open(folder / "imports.txt", os.O_CREAT | os.O_WRONLY)
swap, restore = Updater._swap, Updater._restore
recording = False

def record(event, args):
    if recording and event == "import":
        os.write(imports, f"{args[0]}\n".encode())

def recorded_swap(self, staged):
    global recording
    recording = True
    swap(self, staged)

def recorded_restore(self, process, staged):
    global recording
    restore(self, process, staged)
    recording = False
    (folder / "restored.txt").touch()

sys.addaudithook(record)
Updater._swap, Updater._restore = recorded_swap, recorded_restore
window = module.App(instances=instances)
release = Release("stable", "9.9.9", APPLICATION_DISTRIBUTION)
window.after(300, lambda: window._update_application(release))
window.mainloop()
"""


@pytest.mark.skipif(
    sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="It needs a display"
)
@pytest.mark.parametrize("confirms", ["yes", "no"])
def test_nothing_is_imported_during_the_replacement(tmp_path: Path, confirms: str) -> None:
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(sys.path),
    }
    result = subprocess.run(
        [sys.executable, "-c", WINDOW, str(tmp_path), confirms],
        env=environment,
        timeout=60,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0 and "Error" not in result.stderr, result.stderr
    assert (tmp_path / "imports.txt").read_text(encoding="utf-8") == ""
    expected = b"new" if confirms == "yes" else b"old"
    assert (tmp_path / "application.exe").read_bytes() == expected
    assert (tmp_path / "restored.txt").exists() is (confirms == "no")
    # The preferences are saved before the replacement.
    assert config_file().exists()
