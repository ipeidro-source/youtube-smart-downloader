import json
from pathlib import Path
from typing import Any

import pytest

from youtube_smart_downloader import settings
from youtube_smart_downloader.limits import RETRY_WAIT, VIDEO_PAUSE


@pytest.fixture
def config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "settings.json"
    monkeypatch.setattr(settings, "config_file", lambda: path)
    return path


@pytest.mark.parametrize(
    "text",
    [
        "invalid",
        "[]",
        '{"language": [], "quality": null, "missing": "bad", "mode": 7, '
        '"playlist_subfolder": "false", "destination": {}}',
    ],
)
def test_invalid_settings_are_normalized(config: Path, text: str) -> None:
    config.write_text(text, encoding="utf-8")
    data = settings.load()
    assert data["language"] == "es-ES" and data["quality"] == "best"
    assert "mode" not in data and data["missing"] == "skip"
    assert data["playlist_subfolder"] is True
    assert isinstance(data["destination"], str)


def test_atomic_preferences_round_trip(config: Path) -> None:
    settings.save({"language": "es-ES", "playlist_subfolder": False, "destination": "C:/Videos"})
    assert settings.load()["language"] == "es-ES"
    assert settings.load()["playlist_subfolder"] is False
    assert json.loads(config.read_text(encoding="utf-8"))["destination"] == "C:/Videos"
    assert not list(config.parent.glob("*.tmp"))


def test_failed_atomic_replace_preserves_previous_settings(
    config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.save({"language": "en"})

    def fail(*args: Any) -> None:
        raise PermissionError("fixture")

    monkeypatch.setattr(type(config), "replace", fail)
    with pytest.raises(PermissionError):
        settings.save({"language": "es"})
    assert settings.load()["language"] == "en"
    assert not list(config.parent.glob("*.tmp"))


def test_multi_track_preferences_round_trip(config: Path) -> None:
    prefs = {
        "audio_languages": ["original", "es-ES", "fr"],
        "subtitle_languages": ["es", "en"],
        "default_audio": "fr",
        "automatic_subtitles": True,
        "container": "mkv",
    }
    settings.save(prefs)
    loaded = settings.load()
    assert all(loaded[key] == value for key, value in prefs.items())


def test_initial_languages_and_playback_default(config: Path) -> None:
    data = settings.load()
    assert data["container"] == "mkv"
    assert data["audio_languages"] == ["es-ES", "en"]
    assert data["default_audio"] == "es-ES"
    assert data["subtitle_languages"] == ["es", "en"]


def test_saved_language_selections_are_preserved(config: Path) -> None:
    settings.save({"audio_languages": ["fr"], "default_audio": "fr", "subtitle_languages": []})
    data = settings.load()
    assert data["audio_languages"] == ["fr"]
    assert data["default_audio"] == "fr"
    assert data["subtitle_languages"] == []


def test_legacy_spanish_setup_adopts_new_initial_languages(config: Path) -> None:
    config.write_text(json.dumps({"language": "es-ES"}), encoding="utf-8")
    data = settings.load()
    assert data["container"] == "mkv"
    assert data["audio_languages"] == ["es-ES", "en"]
    assert data["default_audio"] == "es-ES"
    assert data["subtitle_languages"] == ["es", "en"]


def test_settings_of_an_earlier_version_get_the_default_waits(config: Path) -> None:
    config.write_text('{"missing": "fallback", "impersonation": "chrome"}', encoding="utf-8")
    data = settings.load()
    assert data["retry_wait_seconds"] == RETRY_WAIT.default
    assert data["video_pause_seconds"] == VIDEO_PAUSE.default
    assert data["missing"] == "fallback" and data["impersonation"] == "chrome"


@pytest.mark.parametrize("wait", [9, 3601, "60", 60.0, True, None])
def test_wait_out_of_range_is_replaced_alone(config: Path, wait: object) -> None:
    config.write_text(
        json.dumps({"retry_wait_seconds": wait, "video_pause_seconds": 0}), encoding="utf-8"
    )
    data = settings.load()
    assert data["retry_wait_seconds"] == RETRY_WAIT.default
    assert data["video_pause_seconds"] == 0


def test_waits_round_trip(config: Path) -> None:
    settings.save({"retry_wait_seconds": 3600, "video_pause_seconds": 600})
    data = settings.load()
    assert (data["retry_wait_seconds"], data["video_pause_seconds"]) == (3600, 600)


def test_settings_of_an_earlier_version_get_the_default_audio_qualities(config: Path) -> None:
    earlier = {
        "destination": "C:/Videos",
        "audio_languages": ["fr", "es"],
        "subtitle_languages": ["fr"],
        "default_audio": "es",
        "automatic_subtitles": True,
        "container": "mp4",
        "impersonation": "chrome",
        "missing": "fallback",
        "retry_wait_seconds": 90,
        "video_pause_seconds": 0,
        "quality": "720",
        "playlist_subfolder": False,
        "managed_tools_offered": True,
    }
    config.write_text(json.dumps(earlier), encoding="utf-8")
    data = settings.load()
    assert (data["audio_quality"], data["video_audio_quality"]) == ("compatible", "best")
    assert all(data[key] == value for key, value in earlier.items())


@pytest.mark.parametrize("quality", ["opus", "", 1, None, ["best"]])
def test_unknown_audio_quality_is_replaced_alone(config: Path, quality: object) -> None:
    config.write_text(
        json.dumps({"audio_quality": quality, "video_audio_quality": "compatible"}),
        encoding="utf-8",
    )
    data = settings.load()
    assert (data["audio_quality"], data["video_audio_quality"]) == ("compatible", "compatible")


def test_audio_qualities_round_trip(config: Path) -> None:
    settings.save({"audio_quality": "best", "video_audio_quality": "compatible", "quality": "480"})
    data = settings.load()
    assert (data["audio_quality"], data["video_audio_quality"]) == ("best", "compatible")
    assert data["quality"] == "480"


@pytest.mark.parametrize(
    "stored,expected", [("", True), ("null", True), ("0", True), ("false", False)]
)
def test_startup_check_is_on_unless_it_was_turned_off(
    config: Path, stored: str, expected: bool
) -> None:
    value = f'"check_for_updates": {stored}, ' if stored else ""
    config.write_text(f'{{{value}"quality": "720"}}', encoding="utf-8")
    data = settings.load()
    assert data["check_for_updates"] is expected and data["quality"] == "720"


@pytest.mark.parametrize(
    "stored,expected",
    [("", True), ("null", True), ("0", True), ('"false"', True), ("true", True), ("false", False)],
)
def test_narrator_tracks_are_ignored_unless_it_was_turned_off(
    config: Path, stored: str, expected: bool
) -> None:
    value = f'"ignore_narrator_tracks": {stored}, ' if stored else ""
    config.write_text(
        f'{{{value}"quality": "720", "video_audio_quality": "compatible"}}', encoding="utf-8"
    )
    data = settings.load()
    assert data["ignore_narrator_tracks"] is expected
    assert (data["quality"], data["video_audio_quality"]) == ("720", "compatible")
    settings.save(data)
    assert settings.load()["ignore_narrator_tracks"] is expected
