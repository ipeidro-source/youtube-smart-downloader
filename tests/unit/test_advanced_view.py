"""Advanced settings window and the summary of a session, without creating a display."""

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.advanced_view import (
    AdvancedSettings,
    AdvancedWindow,
    impersonation_label,
    parse_wait,
)
from youtube_smart_downloader.app import App, session_summary
from youtube_smart_downloader.core import Preferences
from youtube_smart_downloader.limits import RETRY_WAIT, VIDEO_PAUSE, WaitSetting
from youtube_smart_downloader.storage import DownloadReport


def value(text: str) -> Any:
    return SimpleNamespace(get=lambda: text)


def window(
    retry_wait: str = "120",
    video_pause: str = "0",
    profile: str = "Chrome",
    video_audio: str = "Best quality",
    check: bool = True,
    ignore_narrator: bool = True,
) -> Any:
    return SimpleNamespace(
        missing_menu=value("Use original/default"),
        impersonation_menu=value(profile),
        video_audio_menu=value(video_audio),
        check_switch=SimpleNamespace(get=lambda: int(check)),
        narrator_switch=SimpleNamespace(get=lambda: int(ignore_narrator)),
        retry_wait=value(retry_wait),
        video_pause=value(video_pause),
        error=Mock(),
        on_save=Mock(),
        destroy=Mock(),
    )


@pytest.mark.parametrize("setting", [RETRY_WAIT, VIDEO_PAUSE])
def test_waits_accept_their_whole_range(setting: WaitSetting) -> None:
    for number in (setting.minimum, setting.default, setting.maximum):
        assert parse_wait(f" {number} ", "Wait", setting) == number


@pytest.mark.parametrize("text", ["", "abc", "10.5", "-1", "+20", "1_0", "9", "3601", "٦٠"])
def test_invalid_wait_names_the_field_and_its_range(text: str) -> None:
    with pytest.raises(ValueError, match='"Wait" must be a whole number from 10 to 3600'):
        parse_wait(text, "Wait", RETRY_WAIT)


@pytest.mark.parametrize("profile,stored", [("Chrome", "chrome"), ("Automatic", "auto")])
def test_save_delivers_the_values_and_closes(profile: str, stored: str) -> None:
    view = window(profile=profile)
    AdvancedWindow.save(view)
    view.on_save.assert_called_once_with(AdvancedSettings("fallback", stored, 120, 0))
    view.destroy.assert_called_once()
    assert impersonation_label(stored) == profile


@pytest.mark.parametrize(
    "label,stored", [("Best quality", "best"), ("Most compatible (AAC)", "compatible")]
)
def test_audio_quality_of_the_videos_is_saved_and_shown(label: str, stored: str) -> None:
    view = window(video_audio=label)
    AdvancedWindow.save(view)
    settings = AdvancedSettings("fallback", "chrome", 120, 0, stored)
    view.on_save.assert_called_once_with(settings)
    shown = Mock()
    AdvancedWindow.show(shown, settings)
    shown.video_audio_menu.set.assert_called_once_with(label)


@pytest.mark.parametrize(
    "values,field",
    [(("5", "10"), "Wait before trying again"), (("60", ""), "Pause between videos")],
)
def test_invalid_value_keeps_the_window_open(values: tuple[str, str], field: str) -> None:
    view = window(*values)
    AdvancedWindow.save(view)
    view.on_save.assert_not_called()
    view.destroy.assert_not_called()
    assert field in view.error.configure.call_args.kwargs["text"]


def test_defaults_are_the_ones_of_a_download() -> None:
    prefs = Preferences()
    assert AdvancedSettings() == AdvancedSettings(
        prefs.missing,
        prefs.impersonation,
        RETRY_WAIT.default,
        VIDEO_PAUSE.default,
        "best",
        True,
        True,
    )


def test_saved_values_are_applied_and_stored() -> None:
    app: Any = SimpleNamespace(
        missing=Mock(), impersonation=Mock(), video_audio_quality=Mock(), _save=Mock()
    )
    App._save_advanced(
        app, AdvancedSettings("fallback", "chrome", 120, 0, "compatible", False, False)
    )
    assert app.check_for_updates is False and app.ignore_narrator_tracks is False
    app.video_audio_quality.set.assert_called_once_with("compatible")
    app.missing.set.assert_called_once_with("fallback")
    app.impersonation.set.assert_called_once_with("chrome")
    assert (app.retry_wait_seconds, app.video_pause_seconds) == (120, 0)
    app._save.assert_called_once()


@pytest.mark.parametrize("is_open", [True, False])
def test_late_profiles_reach_an_open_window(is_open: bool) -> None:
    view = Mock()
    view.winfo_exists.return_value = is_open
    app: Any = SimpleNamespace(_advanced_window=view)
    App._set_impersonation_profiles(app, ["chrome"])
    assert app.impersonation_profiles == ["chrome"]
    assert view.set_profiles.called is is_open


def test_showing_the_defaults_fills_in_the_fields_without_saving() -> None:
    view = Mock()
    AdvancedWindow.show(view, AdvancedSettings())
    view.missing_menu.set.assert_called_once_with("Skip video")
    view.impersonation_menu.set.assert_called_once_with("Automatic")
    view.video_audio_menu.set.assert_called_once_with("Best quality")
    view.retry_wait.insert.assert_called_once_with(0, str(RETRY_WAIT.default))
    view.video_pause.insert.assert_called_once_with(0, str(VIDEO_PAUSE.default))
    view.check_switch.select.assert_called_once_with()
    view.narrator_switch.select.assert_called_once_with()
    view.on_save.assert_not_called()


def test_startup_check_is_saved_and_shown_turned_off() -> None:
    view = window(check=False)
    AdvancedWindow.save(view)
    assert view.on_save.call_args.args[0].check_for_updates is False
    shown = Mock()
    AdvancedWindow.show(shown, AdvancedSettings(check_for_updates=False))
    shown.check_switch.deselect.assert_called_once_with()


@pytest.mark.parametrize("on", [True, False])
def test_narrator_setting_is_saved_and_shown(on: bool) -> None:
    view = window(ignore_narrator=on)
    AdvancedWindow.save(view)
    saved = view.on_save.call_args.args[0]
    assert (saved.ignore_narrator_tracks, saved.check_for_updates) == (on, True)
    shown = Mock()
    AdvancedWindow.show(shown, saved)
    assert shown.narrator_switch.select.called is on
    assert shown.narrator_switch.deselect.called is not on


def test_the_window_opens_once_with_the_current_values(monkeypatch: pytest.MonkeyPatch) -> None:
    create = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.AdvancedWindow", create)
    app: Any = SimpleNamespace(
        closing=False,
        missing=value("fallback"),
        impersonation=value("chrome"),
        retry_wait_seconds=120,
        video_pause_seconds=0,
        video_audio_quality=value("compatible"),
        check_for_updates=False,
        ignore_narrator_tracks=False,
        impersonation_profiles=["chrome"],
        _advanced_window=None,
        _save_advanced=Mock(),
    )
    App._show_advanced(app)
    current = AdvancedSettings("fallback", "chrome", 120, 0, "compatible", False, False)
    create.assert_called_once_with(app, current, ["chrome"], app._save_advanced)
    App._show_advanced(app)
    create.assert_called_once()
    app._advanced_window.lift.assert_called_once()


def report(**changes: Any) -> DownloadReport:
    result: Any = {
        "schema_version": 3,
        "content": "video",
        "downloaded": ["a"],
        "archived": [],
        "existing": [],
        "omitted": [],
        "failed": [],
        "incomplete": [],
        "not_processed": [],
        "items": [],
        "directory": "videos",
        "state": "completed",
        "report_path": "videos/report.json",
        "error": "",
    }
    return cast(DownloadReport, {**result, **changes})


def test_summary_of_a_complete_session() -> None:
    assert session_summary(report()) == (
        "Completed: 1 downloaded; 0 already archived; 0 skipped; 0 errors.\n"
        "Report: videos/report.json"
    )


def test_summary_explains_incomplete_results() -> None:
    text = session_summary(
        report(incomplete=["a: es"], not_processed=["b", "c"], failed=["d"], error="Blocked.")
    )
    assert text.splitlines() == [
        "Stopped: 1 downloaded; 0 already archived; 0 skipped; 1 errors.",
        "Downloaded without some subtitles: 1.",
        "Not processed: 2.",
        "Blocked.",
        "Repeat the same list later to continue with the remaining videos.",
        "Report: videos/report.json",
    ]


def test_summary_of_only_subtitles_counts_the_archive_and_the_folder() -> None:
    text = session_summary(
        report(content="subtitles", archived=["c"], existing=["b"], incomplete=["a: es"])
    )
    assert text.splitlines()[:2] == [
        "Completed: 1 downloaded; 1 already archived; 1 already in the folder; "
        "0 skipped; 0 errors.",
        "Downloaded without some subtitles: 1.",
    ]


def test_summary_of_only_audio_counts_the_archive_and_the_folder() -> None:
    text = session_summary(
        report(content="audio", archived=["c"], existing=["b"], incomplete=["a: es"])
    )
    assert text.splitlines()[:2] == [
        "Completed: 1 downloaded; 1 already archived; 1 already in the folder; "
        "0 skipped; 0 errors.",
        "Downloaded without some audio languages: 1.",
    ]
