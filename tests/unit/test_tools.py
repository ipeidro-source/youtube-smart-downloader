import threading
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tools import ToolManager


@pytest.fixture
def manager(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ToolManager:
    monkeypatch.setattr("youtube_smart_downloader.tools.windows_supported", lambda: True)
    monkeypatch.setattr("youtube_smart_downloader.tools.shutil.which", lambda name: name + ".exe")
    monkeypatch.setenv("PATH", "")
    return ToolManager(threading.Event())


def test_probe_checks_version_commands_not_only_path(
    manager: ToolManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    outputs = {
        "yt-dlp.exe": "2026.10.26\n",
        "ffmpeg.exe": "ffmpeg version N-1234-test Copyright\n",
        "ffprobe.exe": "ffprobe version N-1234-test Copyright\n",
        "deno.exe": "deno 2.5.0 (stable)\nv8 1.0",
    }
    run = Mock(side_effect=lambda command, **kwargs: outputs[Path(command[0]).name])
    monkeypatch.setattr(manager.runner, "run", run)
    statuses = manager.probe()
    assert all(s.usable for s in statuses)
    assert [s.version for s in statuses] == ["2026.10.26", "N-1234-test", "N-1234-test", "2.5.0"]
    assert [call.args[0][1] for call in run.call_args_list] == [
        "--version",
        "-version",
        "-version",
        "--version",
    ]
    # The official yt-dlp executable takes seconds to start.
    assert [call.kwargs["timeout"] for call in run.call_args_list] == [30, 5, 5, 5]


def test_probe_distinguishes_missing_broken_and_unrecognized_tools(
    manager: ToolManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "youtube_smart_downloader.tools.shutil.which",
        lambda name: None if name == "ffprobe" else name,
    )

    def run(command: list[str], **kwargs: Any) -> str:
        if Path(command[0]).name == "ffmpeg":
            raise RuntimeError("broken executable")
        if Path(command[0]).name == "deno":
            raise TimeoutError("silent tool")
        return "not a version"

    monkeypatch.setattr(manager.runner, "run", run)
    statuses = manager.probe()
    assert not any(s.usable for s in statuses)
    assert "Unrecognized" in statuses[0].error
    assert "broken" in statuses[1].error
    assert not statuses[2].path
    assert "silent" in statuses[3].error


def test_tool_checks_can_be_cancelled_before_spawning(
    manager: ToolManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Mock()
    monkeypatch.setattr(manager.runner, "run", run)
    manager.runner.cancel_event.set()
    with pytest.raises(Cancelled):
        manager.probe()
    run.assert_not_called()
