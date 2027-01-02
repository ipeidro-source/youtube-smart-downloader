import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import platforms, processes
from youtube_smart_downloader.processes import Cancelled, ProcessRunner


def test_error_text_is_failure_even_if_child_returns_zero() -> None:
    runner = ProcessRunner(threading.Event())
    with pytest.raises(RuntimeError, match="fixture"):
        runner.run([sys.executable, "-c", "print('ERROR: fixture')"])


@pytest.mark.parametrize(
    "system,variable,expected",
    [
        ("macos", None, "/etc/ssl/cert.pem"),
        ("macos", "/own.pem", "/own.pem"),
        ("linux", None, "None"),
        ("windows", None, "None"),
    ],
)
def test_tools_receive_the_certificates_of_macos(
    monkeypatch: pytest.MonkeyPatch, system: str, variable: str | None, expected: str
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    if variable:
        monkeypatch.setenv("SSL_CERT_FILE", variable)
    code = "import os; print(os.environ.get('SSL_CERT_FILE'))"
    runner = ProcessRunner(threading.Event())
    assert runner.run([sys.executable, "-c", code]) == expected


def test_nonzero_return_is_failure() -> None:
    with pytest.raises(RuntimeError):
        ProcessRunner(threading.Event()).run([sys.executable, "-c", "raise SystemExit(2)"])


@pytest.mark.parametrize(
    "code,timeout,error",
    [
        ("raise SystemExit(2)", None, RuntimeError),
        ("import time; time.sleep(30)", 0.2, TimeoutError),
    ],
)
def test_errors_name_the_tool_without_its_path(
    code: str, timeout: float | None, error: type[Exception]
) -> None:
    runner = ProcessRunner(threading.Event())
    with pytest.raises(error) as caught:
        runner.run([sys.executable, "-c", code], timeout=timeout)
    assert str(caught.value).startswith(Path(sys.executable).stem + " ")
    assert str(Path(sys.executable).parent) not in str(caught.value)


def test_pre_cancelled_job_does_not_spawn(monkeypatch: pytest.MonkeyPatch) -> None:
    spawn = Mock()
    monkeypatch.setattr("subprocess.Popen", spawn)
    event = threading.Event()
    event.set()
    with pytest.raises(Cancelled):
        ProcessRunner(event).run(["not-started"])
    spawn.assert_not_called()


def test_cancel_stops_silent_child_without_waiting_for_output() -> None:
    event = threading.Event()
    timer = threading.Timer(0.3, event.set)
    timer.start()
    try:
        with pytest.raises(Cancelled):
            ProcessRunner(event).run([sys.executable, "-c", "import time; time.sleep(30)"])
    finally:
        timer.cancel()


def test_output_is_bounded_except_metadata() -> None:
    runner = ProcessRunner(threading.Event())
    command = [sys.executable, "-c", "for i in range(100): print(i)"]
    assert len(runner.run(command).splitlines()) == 30
    assert len(runner.run(command, capture_all=True).splitlines()) == 100


def test_cancellation_also_stops_descendants(tmp_path: Path) -> None:
    event = threading.Event()
    survivor = tmp_path / "surviving-child.txt"
    child = (
        "import time; from pathlib import Path; time.sleep(1.5); Path("
        + repr(str(survivor))
        + ").write_text('survived')"
    )
    parent = (
        "import subprocess,sys,time; subprocess.Popen([sys.executable, '-c', "
        + repr(child)
        + "]); print('READY', flush=True); time.sleep(30)"
    )
    watchdog = threading.Timer(5, event.set)
    watchdog.start()
    try:
        with pytest.raises(Cancelled):
            ProcessRunner(event).run(
                [sys.executable, "-c", parent],
                on_line=lambda line: event.set() if line == "READY" else None,
            )
    finally:
        watchdog.cancel()
    time.sleep(1.8)
    assert not survivor.exists(), "A descendant process survived cancellation"


# Starts a program that outlives it, and writes its identifier.
ORPHAN = (
    "import subprocess,sys; child = subprocess.Popen([sys.executable, '-c', "
    "'import time; time.sleep(30)']{options}); print(child.pid, flush=True)"
)


def running(pid: int) -> bool:
    """Tell whether a process is running. One that has ended can still be listed."""
    command = ["ps", "-o", "stat=", "-p", str(pid)]
    state = subprocess.run(command, capture_output=True, text=True, check=False).stdout.strip()
    return bool(state) and not state.startswith("Z")


def assert_stopped(pid: int) -> None:
    deadline = time.monotonic() + 5
    while running(pid):
        assert time.monotonic() < deadline, "A program survived its parent"
        time.sleep(0.05)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no process groups")
@pytest.mark.parametrize("options", ["", ", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL"])
def test_program_without_its_parent_is_stopped(options: str) -> None:
    """Also if it keeps the output of its parent open, which would never end."""
    started = time.monotonic()
    command = [sys.executable, "-c", ORPHAN.format(options=options)]
    output = ProcessRunner(threading.Event()).run(command)
    assert time.monotonic() - started < 15
    assert_stopped(int(output))


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no process groups")
def test_cancellation_stops_a_program_without_its_parent() -> None:
    event = threading.Event()
    found: list[int] = []

    def cancel(line: str) -> None:
        found.append(int(line))
        assert running(found[0])
        event.set()

    with pytest.raises(Cancelled):
        ProcessRunner(event).run([sys.executable, "-c", ORPHAN.format(options="")], on_line=cancel)
    assert_stopped(found[0])


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no process groups")
@pytest.mark.parametrize("error", [ProcessLookupError, PermissionError])
def test_group_that_has_ended_is_not_an_error(
    monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    """macOS denies the permission while it still lists the processes of the group."""
    monkeypatch.setattr("os.killpg", Mock(side_effect=error))
    assert ProcessRunner(threading.Event()).run([sys.executable, "-c", "print('ok')"]) == "ok"


if sys.platform != "win32":
    import fcntl

    LOCKS = """
import fcntl, sys, time
file = open(sys.argv[1], "w")
fcntl.lockf(file, fcntl.LOCK_EX)
print("READY", flush=True)
time.sleep(30)
"""

    class Group:
        """A program and another one of its group, which keeps a lock.

        The second one is a child of the test, so it is still listed after it ends.
        """

        def __init__(self, path: Path) -> None:
            self.path = path
            sleep = [sys.executable, "-c", "import time; time.sleep(30)"]
            self.first = subprocess.Popen(sleep, process_group=0)
            self.second = subprocess.Popen(
                [sys.executable, "-c", LOCKS, str(path)],
                process_group=self.first.pid,
                stdout=subprocess.PIPE,
            )
            assert self.second.stdout is not None
            assert self.second.stdout.readline() == b"READY\n"

        def is_locked(self) -> bool:
            with self.path.open("w") as file:
                try:
                    fcntl.lockf(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return True
            return False

        def end(self) -> None:
            for process in (self.first, self.second):
                process.kill()
                process.wait()
            assert self.second.stdout is not None
            self.second.stdout.close()

    @pytest.fixture
    def group(tmp_path: Path) -> Iterator[Group]:
        result = Group(tmp_path / "lock")
        yield result
        result.end()

    def only_stop_the_first(monkeypatch: pytest.MonkeyPatch) -> None:
        """Make the second program survive the signal."""
        send = os.killpg

        def killpg(pid: int, number: int) -> None:
            if number == signal.SIGKILL:
                os.kill(pid, number)
            else:
                send(pid, number)

        monkeypatch.setattr(os, "killpg", killpg)

    def test_stopping_waits_for_the_programs_that_end_later(
        group: Group, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        only_stop_the_first(monkeypatch)
        assert group.is_locked()
        timer = threading.Timer(0.3, group.second.kill)
        timer.start()
        ProcessRunner.stop_tree(group.first)
        locked = group.is_locked()
        timer.join()
        assert not locked

    def test_stopping_does_not_wait_for_a_program_that_is_only_listed(group: Group) -> None:
        started = time.monotonic()
        ProcessRunner.stop_tree(group.first)
        assert time.monotonic() - started < processes._STOP_TIMEOUT_SECONDS / 2
        assert group.second.returncode is None and not group.is_locked()

    def test_program_that_does_not_end_is_reported(
        group: Group, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        only_stop_the_first(monkeypatch)
        monkeypatch.setattr(processes, "_STOP_TIMEOUT_SECONDS", 0.3)
        with pytest.raises(RuntimeError, match="Could not confirm"):
            ProcessRunner.stop_tree(group.first)
        assert group.is_locked()


def test_timeout_stops_a_silent_process() -> None:
    with pytest.raises(TimeoutError, match="within"):
        ProcessRunner(threading.Event()).run(
            [sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.2
        )


@pytest.mark.parametrize("exits", [True, False])
def test_taskkill_error_matters_only_if_the_process_does_not_finish(
    monkeypatch: pytest.MonkeyPatch, exits: bool
) -> None:
    process = Mock()
    process.poll.return_value = None
    process.wait.side_effect = None if exits else [subprocess.TimeoutExpired("yt-dlp", 1), 0]
    monkeypatch.setattr("youtube_smart_downloader.processes.sys.platform", "win32")
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=128, stderr=b"x")))
    if exits:
        ProcessRunner.stop_tree(process)
        process.kill.assert_not_called()
    else:
        with pytest.raises(RuntimeError, match="Could not confirm"):
            ProcessRunner.stop_tree(process)
        process.kill.assert_called_once()
