"""Update of the executable with a local server and synthetic files, without packaging it."""

import errno
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from test_managed_tools import FakeGitHub, entry, github

from youtube_smart_downloader import app_update
from youtube_smart_downloader.app_update import (
    INSTANCES,
    Instances,
    RestoreError,
    StartError,
    UpdateError,
    Updater,
    clean,
    find_update,
    leftovers,
    previous_path,
    release_client,
    release_page,
    reports_version,
    write_result,
)
from youtube_smart_downloader.processes import Cancelled, ProcessRunner
from youtube_smart_downloader.tool_releases import (
    APPLICATION_DISTRIBUTION,
    ManagedError,
    Release,
    ReleaseClient,
)

__all__ = ["github"]

FILES = ["YouTubeSmartDownloader.exe", "SHA256SUMS.txt"]
NEW = Release("stable", "0.9.1", APPLICATION_DISTRIBUTION)
OLD_CONTENT, NEW_CONTENT = b"the installed version", b"the new version"


def app_entry(tag: str, files: list[str] = FILES, **values: Any) -> dict[str, object]:
    return {**entry(tag, files, days=0), "immutable": True, **values}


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
    """Windows uses its own locks. The other systems imitate them, one owner for each byte."""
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
def open_instances() -> Iterator[Callable[[], Instances]]:
    created: list[Instances] = []

    def create() -> Instances:
        created.append(Instances())
        return created[-1]

    yield create
    for instances in created:
        instances.leave()


@pytest.fixture
def client(github: FakeGitHub) -> ReleaseClient:
    return ReleaseClient(
        lambda: None,
        base=github.base,
        api=github.base + "/api",
        origins=frozenset({github.base}),
    )


# Discovery


def test_highest_version_is_offered_at_once(
    client: ReleaseClient, github: FakeGitHub, tmp_path: Path
) -> None:
    github.releases = [app_entry("v0.9.1"), app_entry("v0.10.0"), app_entry("v0.9.2")]
    found = find_update(client, current="0.9.0", cache_path=tmp_path / "cache.json")
    assert found is not None
    assert (found.version, found.tag, found.file) == ("0.10.0", "v0.10.0", FILES[0])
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
        entry("v0.9.1", FILES),
        app_entry("0.9.1"),
        app_entry("v0.9.1-rc1"),
        app_entry("v0.9"),
        app_entry("v0.9.1", FILES[:1]),
        app_entry("v0.9.1", FILES[1:]),
    ],
)
def test_nothing_else_is_offered(
    client: ReleaseClient, github: FakeGitHub, tmp_path: Path, release: dict[str, object]
) -> None:
    github.releases = [release]
    assert find_update(client, current="0.9.0", cache_path=tmp_path / "cache.json") is None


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


# Verification


class Program:
    """The installed executable in its folder, and what its new version does."""

    def __init__(self, folder: Path, client: ReleaseClient, instances: Instances) -> None:
        folder.mkdir()
        self.folder = folder
        self.path = folder / "My downloader.exe"
        self.path.write_bytes(OLD_CONTENT)
        self.neighbour = folder / "YouTubeSmartDownloader.ytsd-previous.exe"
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


def publish(github: FakeGitHub, sums: str | None = None) -> None:
    digest = hashlib.sha256(NEW_CONTENT).hexdigest()
    github.publish(
        NEW,
        NEW_CONTENT,
        f"{digest}  {FILES[0]}\n{'1' * 64}  other.zip\n" if sums is None else sums,
    )


def test_download_is_verified_and_tested_next_to_the_executable(program: Program) -> None:
    percentages: list[int] = []
    staged = program.updater.prepare(NEW, percentages.append)
    assert staged.parent == program.folder and staged in leftovers(program.path)
    assert program.files() == {program.path.name: OLD_CONTENT, staged.name: NEW_CONTENT}
    assert percentages[-1] == 100
    ((executable, option, result),) = program.runner.commands
    assert (executable, option) == (str(staged), "--smoke-test")
    assert not Path(result).parent.exists()


@pytest.mark.parametrize("sums", ["", f"{'0' * 64}  {FILES[0]}\n"])
def test_wrong_checksum_never_runs_the_file(
    program: Program, github: FakeGitHub, sums: str
) -> None:
    publish(github, sums)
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
    with pytest.raises(UpdateError, match="antivirus may be blocking it"):
        program.updater.prepare(NEW, lambda _: None)
    assert program.unchanged()


def test_cancelled_download_is_deleted(program: Program) -> None:
    def cancel(_percentage: int) -> None:
        raise Cancelled

    with pytest.raises(Cancelled):
        program.updater.prepare(NEW, cancel)
    assert program.unchanged()


def test_full_disk_is_explained(program: Program, monkeypatch: pytest.MonkeyPatch) -> None:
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
            FullDisk(opened(path, mode)) if mode == "xb" else opened(path, mode, *args, **kwargs)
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
        "My downloader.ytsd-previous.exe": OLD_CONTENT,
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
        program.folder / "My downloader.ytsd-update-0a1b2c3d.exe",
    ]
    for path in files:
        path.write_bytes(b"left")
    return files


def test_only_the_files_of_this_executable_are_deleted(
    program: Program, leftover_files: list[Path]
) -> None:
    others = [
        program.folder / name
        for name in (
            "My downloader (1).exe",
            "My downloader.ytsd-update-.exe",
            "My downloader.ytsd-update-0a1b.exe.txt",
            "Other.ytsd-update-0a1b2c3d.exe",
        )
    ]
    for path in others:
        path.write_bytes(b"other")
    assert sorted(leftovers(program.path)) == sorted(leftover_files)
    clean(program.path, program.instances, threading.Event())
    assert leftovers(program.path) == []
    assert all(path.exists() for path in (program.path, program.neighbour, *others))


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
    unknown = Instances(tmp_path / "application" / "My downloader.exe" / "lock")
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

if sys.platform != "win32":
    taken = set()
    app_update._lock = lambda file, offset: offset not in taken and not taken.add(offset)
    app_update._unlock = lambda file, offset: taken.discard(offset)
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
        "APPDATA": str(tmp_path / "roaming"),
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
    assert (tmp_path / "roaming/YouTubeSmartDownloader/settings.json").exists()
