import json
import threading
from pathlib import Path
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import Preferences
from youtube_smart_downloader.engine import DownloadEngine
from youtube_smart_downloader.settings import normalize
from youtube_smart_downloader.tools import ToolManager, parse_impersonation_targets


def test_available_browser_families_exclude_unavailable_profiles() -> None:
    output = """Client OS Source
Chrome-120 Windows-10 curl_cffi
Chrome-152 Macos-26 curl_cffi
Firefox-155 Windows-10 curl_cffi
Safari-27 Macos-27 curl_cffi (not available)
"""
    assert parse_impersonation_targets(output) == ["chrome", "firefox"]
    manager = ToolManager(threading.Event())
    manager.runner.run = Mock(side_effect=RuntimeError("not supported"))  # type: ignore[method-assign]
    assert manager.impersonation_targets("yt-dlp") == []


@pytest.mark.parametrize("profile", ["auto", "chrome", "firefox"])
def test_profile_applies_to_metadata_media_and_subtitles(profile: str) -> None:
    engine = DownloadEngine(Mock(), Mock())
    engine.impersonation = profile
    engine.runner.run = Mock(return_value=json.dumps({"id": "abcdefghijk"}))  # type: ignore[method-assign]
    engine._metadata("https://youtu.be/abcdefghijk")
    engine._run(["--load-info-json", "media.json"])
    engine._run(["--skip-download", "--write-subs", "--load-info-json", "subs.json"])
    for call in engine.runner.run.call_args_list:
        command = call.args[0]
        assert ("--impersonate" in command) == (profile != "auto")
        if profile != "auto":
            assert command[command.index("--impersonate") + 1] == profile


def test_unavailable_forced_profile_fails_before_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ToolManager, "impersonation_targets", lambda self, yt_dlp: [])
    engine = DownloadEngine(Mock(), Mock())
    metadata = Mock()
    monkeypatch.setattr(engine, "missing_tools", lambda: [])
    monkeypatch.setattr(engine, "_metadata", metadata)
    with pytest.raises(ValueError, match="unavailable.*Advanced settings > Impersonation"):
        engine.download(
            "https://youtu.be/abcdefghijk", tmp_path, False, Preferences(impersonation="chrome")
        )
    metadata.assert_not_called()
    assert engine.report and engine.report["state"] == "failed"


def test_settings_default_validation_and_preserved_choice() -> None:
    assert normalize({})["impersonation"] == "auto"
    assert normalize({"impersonation": "chrome"})["impersonation"] == "chrome"
    assert normalize({"impersonation": []})["impersonation"] == "auto"
    with pytest.raises(ValueError, match="impersonation"):
        Preferences(impersonation="--bad option").validate()
