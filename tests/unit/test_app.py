"""UI lifecycle checks without creating a display or running an event loop."""

import queue
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from unittest.mock import Mock

import customtkinter as ctk
import pytest

from youtube_smart_downloader.advanced_view import VIDEO_AUDIO_QUALITY_LABELS
from youtube_smart_downloader.app import (
    AUDIO_QUALITY_LABELS,
    VIDEO_QUALITY_LABELS,
    App,
    language_options,
)
from youtube_smart_downloader.core import AUDIO_QUALITIES, QUALITY
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.tool_updates import PinState, UpdateState
from youtube_smart_downloader.tools import SPECS, ToolPaths, ToolStatus


def test_close_waits_for_worker_and_requests_cancellation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.askyesno", lambda *args: True)
    app: Any = SimpleNamespace(
        closing=False,
        worker=Mock(),
        engine=Mock(),
        _save=Mock(),
        start_button=Mock(),
        install_button=Mock(),
        cancel_button=Mock(),
        status_label=Mock(),
        destroy=Mock(),
        after=Mock(),
        check_event=threading.Event(),
        check_worker=None,
        clean_event=threading.Event(),
        clean_worker=None,
        release_event=threading.Event(),
        release_worker=None,
        _replacing=False,
        import_button=Mock(),
    )
    app.worker.is_alive.return_value = True
    app._finish_close = lambda: App._finish_close(app)
    App._close(app)
    app.engine.cancel.assert_called_once()
    app.destroy.assert_not_called()
    assert app.closing
    assert app.after.call_args.args[0] == 100
    app.worker.is_alive.return_value = False
    App._finish_close(app)
    app.destroy.assert_called_once()


def test_preference_write_error_is_shown_without_aborting_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("youtube_smart_downloader.app.save", Mock(side_effect=OSError("read only")))
    warning = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.showwarning", warning)
    app: Any = SimpleNamespace(
        **{
            key: Mock()
            for key in (
                "destination",
                "default_audio",
                "automatic_subtitles",
                "output_container",
                "impersonation",
                "missing",
                "quality",
                "audio_quality",
                "video_audio_quality",
                "subfolder",
                "_log",
            )
        }
    )
    app.audio_languages = ["es"]
    app.subtitle_languages = []
    app.managed_tools_offered = False
    app.check_for_updates = True
    app.ignore_narrator_tracks = True
    app.retry_wait_seconds = 60
    app.video_pause_seconds = 10
    App._save(app)
    warning.assert_called_once()
    app._log.assert_called_once()


def tools_ui() -> Any:
    app: Any = SimpleNamespace(
        closing=False,
        worker=None,
        start_button=Mock(),
        cancel_button=Mock(),
        install_button=Mock(),
        import_button=Mock(),
        status_label=Mock(),
        _log=Mock(),
        _close=Mock(),
        _request_install=Mock(),
        _show_update_notice=Mock(),
        managed_tools_offered=True,
        _notice_shown=False,
        _refresh_tools_window=Mock(),
        _refresh_about=Mock(),
    )
    app._set_busy = lambda busy: App._set_busy(app, busy)
    app._set_tool_statuses = lambda *args: App._set_tool_statuses(app, *args)
    return app


def test_working_tools_allow_startup_without_a_popup(monkeypatch: pytest.MonkeyPatch) -> None:
    ask = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.askyesno", ask)
    app = tools_ui()
    App._tools_local(
        app,
        [ToolStatus(spec, path="/tools/" + spec.name, version="1.0") for spec in SPECS],
        UpdateState(),
    )
    assert app.tools_ready
    app.start_button.configure.assert_called_with(state="normal")
    ask.assert_not_called()


@pytest.mark.parametrize(
    "update,visible", [("unknown", False), ("current", False), ("available", True)]
)
def test_update_button_only_appears_for_confirmed_updates(
    update: Literal["unknown", "current", "available"], visible: bool
) -> None:
    app = tools_ui()
    app.tools_ready = True
    App._tools_updates(
        app,
        [ToolStatus(SPECS[0], path="/tool", version="1.0", update=update)],
        UpdateState(pins=PinState()),
    )
    assert app.install_button.pack.called is visible
    assert app.install_button.pack_forget.called is not visible
    app.start_button.configure.assert_called_with(state="normal")


@pytest.mark.parametrize("choice,playlist", [(True, True), (False, False), (None, None)])
@pytest.mark.parametrize("start,end", [("", ""), ("1", "3"), ("bad", "")])
def test_ambiguous_link_requires_scope_choice(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    choice: bool | None,
    playlist: bool | None,
    start: str,
    end: str,
) -> None:
    monkeypatch.setattr(
        "youtube_smart_downloader.app.messagebox.askyesnocancel", lambda *args: choice
    )
    engine = Mock()
    error = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.showerror", error)
    monkeypatch.setattr(
        "youtube_smart_downloader.app.DownloadEngine", lambda *args, **kwargs: engine
    )
    monkeypatch.setattr(
        "youtube_smart_downloader.app.threading.Thread",
        lambda target: SimpleNamespace(start=target),
    )

    def value(text: object) -> Any:
        return SimpleNamespace(get=lambda: text)

    app: Any = SimpleNamespace(
        tools_ready=True,
        tool_statuses=[ToolStatus(SPECS[0], path="/checked/yt-dlp", version="1.0")],
        worker=None,
        imported_links=[],
        range_start=value(start),
        range_end=value(end),
        url=value("https://www.youtube.com/watch?v=abcdefghijk&list=PL_test"),
        destination=value(str(tmp_path)),
        audio_languages=["es"],
        subtitle_languages=[],
        default_audio=value("es"),
        automatic_subtitles=value(False),
        output_container=value("mp4"),
        impersonation=value("auto"),
        missing=value("skip"),
        retry_wait_seconds=90,
        video_pause_seconds=0,
        quality=value("best"),
        audio_quality=value("compatible"),
        video_audio_quality=value("best"),
        ignore_narrator_tracks=False,
        content=value("video"),
        subfolder=value(True),
        _save=Mock(),
        _set_busy=Mock(),
        bar=Mock(),
        events=queue.Queue(),
    )
    App._start(app)
    if choice is None or (playlist and start) or start == "bad":
        engine.download.assert_not_called()
        if choice is not None:
            error.assert_called_once()
    else:
        assert engine.download.call_args.args[2] is playlist
        expected = (
            "https://www.youtube.com/playlist?list=PL_test"
            if playlist
            else "https://www.youtube.com/watch?v=abcdefghijk"
        )
        assert engine.download.call_args.args[0] == (
            DownloadRequest(expected, TimeRange(1, 3)) if start else expected
        )


def test_txt_import_requires_review_before_discarding_invalid_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    text_file = tmp_path / "links.txt"
    text_file.write_text(
        "https://youtu.be/abcdefghijk\ninvalid\nhttps://youtu.be/abcdefghijk", encoding="utf-8"
    )
    monkeypatch.setattr(
        "youtube_smart_downloader.app.filedialog.askopenfilename", lambda **kwargs: str(text_file)
    )
    ask = Mock(return_value=False)
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.askyesno", ask)
    app: Any = SimpleNamespace(_log=Mock(), url=Mock(), imported_links=[], input_label=Mock())
    App._import_links(app)
    assert not app.imported_links and not app.url.set.called
    assert "1 invalid lines and 1 duplicates" in ask.call_args.args[1]
    ask.return_value = True
    App._import_links(app)
    assert app.imported_links == [DownloadRequest("https://www.youtube.com/watch?v=abcdefghijk")]
    assert app.imported_name == "links"


def test_txt_name_is_forwarded_to_the_download_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    engine = Mock()
    create = Mock(return_value=engine)
    monkeypatch.setattr("youtube_smart_downloader.app.DownloadEngine", create)
    monkeypatch.setattr(
        "youtube_smart_downloader.app.threading.Thread",
        lambda target: SimpleNamespace(start=target),
    )

    def value(text: object) -> Any:
        return SimpleNamespace(get=lambda: text)

    app: Any = SimpleNamespace(
        tools_ready=True,
        tool_statuses=[ToolStatus(SPECS[0], path="/checked/yt-dlp", version="1.0")],
        worker=None,
        imported_links=["https://www.youtube.com/watch?v=abcdefghijk"],
        imported_name="My links",
        destination=value(str(tmp_path)),
        audio_languages=["es"],
        subtitle_languages=[],
        default_audio=value("es"),
        automatic_subtitles=value(False),
        output_container=value("mp4"),
        impersonation=value("auto"),
        missing=value("skip"),
        retry_wait_seconds=90,
        video_pause_seconds=0,
        quality=value("best"),
        audio_quality=value("best"),
        video_audio_quality=value("compatible"),
        ignore_narrator_tracks=False,
        content=value("video"),
        subfolder=value(True),
        _save=Mock(),
        _set_busy=Mock(),
        bar=Mock(),
        events=queue.Queue(),
    )
    App._start(app)
    # The job runs the executable that the tool check approved.
    assert create.call_args.kwargs == {"tools": ToolPaths(yt_dlp="/checked/yt-dlp")}
    assert engine.download.call_args.kwargs["batch_name"] == "My links"
    prefs = engine.download.call_args.args[3]
    assert prefs.playlist_subfolder
    assert (prefs.retry_wait_seconds, prefs.video_pause_seconds) == (90, 0)
    assert (prefs.audio_quality, prefs.video_audio_quality) == ("best", "compatible")
    assert not prefs.ignore_narrator_tracks


def test_editing_the_input_clears_the_previous_txt_name() -> None:
    app: Any = SimpleNamespace(
        imported_links=["old link"],
        imported_name="Old list",
        range_start=Mock(),
        range_end=Mock(),
        start_entry=Mock(),
        end_entry=Mock(),
        url=SimpleNamespace(get=lambda: "https://youtu.be/abcdefghijk"),
        input_label=Mock(),
    )
    App._input_changed(app)
    assert app.imported_name is None and app.imported_links == []
    app.range_start.set.assert_called_once_with("")
    app.range_end.set.assert_called_once_with("")
    app.start_entry.configure.assert_called_with(state="normal")


@pytest.mark.parametrize(
    "url,state",
    [
        ("https://youtu.be/abcdefghijk", "normal"),
        ("https://youtu.be/abcdefghijk?list=PL_test", "normal"),
        ("https://www.youtube.com/playlist?list=PL_test", "disabled"),
        ("TXT: links.txt", "disabled"),
        ("invalid", "disabled"),
    ],
)
def test_time_fields_follow_input_kind(url: str, state: str) -> None:
    app: Any = SimpleNamespace(
        url=SimpleNamespace(get=lambda: url),
        input_label=Mock(),
        range_start=Mock(),
        range_end=Mock(),
        start_entry=Mock(),
        end_entry=Mock(),
    )
    App._input_changed(app)
    app.start_entry.configure.assert_called_with(state=state)
    app.end_entry.configure.assert_called_with(state=state)
    app.range_start.set.assert_called_once_with("")
    app.range_end.set.assert_called_once_with("")


def test_txt_import_keeps_ranges_and_disables_manual_fields(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    text_file = tmp_path / "clips.txt"
    text_file.write_text(
        "https://youtu.be/abcdefghijk;1;3\nhttps://youtu.be/abcdefghijk;3;", encoding="utf-8"
    )
    monkeypatch.setattr(
        "youtube_smart_downloader.app.filedialog.askopenfilename", lambda **kwargs: str(text_file)
    )
    app: Any = SimpleNamespace(
        _log=Mock(),
        imported_links=[],
        input_label=Mock(),
        range_start=Mock(),
        range_end=Mock(),
        start_entry=Mock(),
        end_entry=Mock(),
    )

    def set_source(text: str) -> None:
        app.url.get = lambda: text
        App._input_changed(app)

    app.url = SimpleNamespace(set=set_source)
    App._import_links(app)
    assert [request.time_range for request in app.imported_links] == [TimeRange(1, 3), TimeRange(3)]
    app.start_entry.configure.assert_called_with(state="disabled")
    app.end_entry.configure.assert_called_with(state="disabled")


def test_track_removal_preserves_an_audio_and_updates_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    warning = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.showwarning", warning)
    default = {"value": "en"}
    app: Any = SimpleNamespace(
        audio_languages=["es", "en"],
        subtitle_languages=["es"],
        default_audio=SimpleNamespace(
            get=lambda: default["value"], set=lambda x: default.update(value=x)
        ),
        _render_tracks=Mock(),
    )
    App._remove_track(app, "en", True)
    assert app.audio_languages == ["es"] and default["value"] == "es"
    App._remove_track(app, "es", True)
    warning.assert_called_once()
    assert app.audio_languages == ["es"]
    App._remove_track(app, "es", False)
    assert not app.subtitle_languages


def test_track_order_and_dropdown_language_deduplication() -> None:
    app: Any = SimpleNamespace(
        audio_languages=["es", "en"],
        subtitle_languages=[],
        _render_tracks=Mock(),
        audio_list=Mock(),
        subtitle_list=Mock(),
        language_menu=Mock(),
        subtitle_menu=Mock(),
    )
    App._move_track(app, "en", True, -1)
    assert app.audio_languages == ["en", "es"]
    App._add_track(app, True, "Portuguese (Brazil) [pt-BR]")
    assert app.audio_languages == ["en", "es", "pt-BR"]
    App._add_track(app, True, "Portuguese (Brazil) [pt-BR]")
    assert len(app.audio_languages) == 3
    App._add_track(app, False, "French [fr]")
    assert app.subtitle_languages == ["fr"]
    assert "original" in language_options(True).values()
    assert "original" not in language_options(False).values()
    assert "auto" not in language_options(False).values()


def test_only_subtitles_disables_the_controls_of_the_video_and_keeps_their_values() -> None:
    controls = [Mock(spec=ctk.CTkButton), Mock(spec=ctk.CTkOptionMenu), Mock(spec=ctk.CTkLabel)]
    app: Any = SimpleNamespace(
        content=Mock(),
        content_controls=((controls, {"video"}),),
        _enable_controls=App._enable_controls,
        _show_quality=Mock(),
    )
    App._content_changed(app, "Subtitles only")
    app.content.set.assert_called_once_with("subtitles")
    for control in controls:
        control.configure.assert_any_call(state="disabled")
    controls[1].set.assert_not_called()
    disabled_color = controls[0].configure.call_args
    App._content_changed(app, "Video")
    app.content.set.assert_called_with("video")
    for control in controls:
        control.configure.assert_any_call(state="normal")
    assert controls[0].configure.call_args != disabled_color


@pytest.mark.parametrize(
    "label,enabled",
    [
        ("Video", {"video", "audio", "subtitles"}),
        ("Audio only", {"audio"}),
        ("Subtitles only", {"subtitles"}),
    ],
)
def test_each_choice_enables_the_controls_that_apply(label: str, enabled: set[str]) -> None:
    video, audio, subtitles = (Mock(spec=ctk.CTkCheckBox) for _ in range(3))
    app: Any = SimpleNamespace(
        content=Mock(),
        content_controls=(
            ([video], {"video"}),
            ([audio], {"video", "audio"}),
            ([subtitles], {"video", "subtitles"}),
        ),
        _enable_controls=App._enable_controls,
        _show_quality=Mock(),
    )
    App._content_changed(app, label)
    for name, control in (("video", video), ("audio", audio), ("subtitles", subtitles)):
        state = "normal" if name in enabled else "disabled"
        control.configure.assert_any_call(state=state)


@pytest.mark.parametrize("languages", [["es"], []])
def test_what_to_download_reaches_the_job_and_needs_a_subtitle_language(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, languages: list[str]
) -> None:
    engine = Mock()
    error = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.showerror", error)
    monkeypatch.setattr("youtube_smart_downloader.app.DownloadEngine", Mock(return_value=engine))
    monkeypatch.setattr(
        "youtube_smart_downloader.app.threading.Thread",
        lambda target: SimpleNamespace(start=target),
    )

    def value(text: object) -> Any:
        return SimpleNamespace(get=lambda: text)

    app: Any = SimpleNamespace(
        tools_ready=True,
        tool_statuses=[],
        worker=None,
        imported_links=["https://www.youtube.com/watch?v=abcdefghijk"],
        imported_name="My links",
        destination=value(str(tmp_path)),
        audio_languages=["es"],
        subtitle_languages=languages,
        default_audio=value("es"),
        automatic_subtitles=value(False),
        output_container=value("mp4"),
        impersonation=value("auto"),
        missing=value("skip"),
        retry_wait_seconds=90,
        video_pause_seconds=0,
        quality=value("best"),
        audio_quality=value("compatible"),
        video_audio_quality=value("best"),
        ignore_narrator_tracks=False,
        content=value("subtitles"),
        subfolder=value(True),
        _save=Mock(),
        _set_busy=Mock(),
        bar=Mock(),
        events=queue.Queue(),
    )
    App._start(app)
    if languages:
        assert engine.download.call_args.args[3].content == "subtitles"
        error.assert_not_called()
    else:
        engine.download.assert_not_called()
        assert "at least one subtitle language" in error.call_args.args[1]


def test_what_to_download_is_not_a_saved_preference(monkeypatch: pytest.MonkeyPatch) -> None:
    save = Mock()
    monkeypatch.setattr("youtube_smart_downloader.app.save", save)
    App._save(Mock(audio_languages=["es"], subtitle_languages=[]))
    assert "content" not in save.call_args.args[0]
    saved = save.call_args.args[0]
    assert {"audio_languages", "quality", "container"} <= set(saved)
    assert {"audio_quality", "video_audio_quality", "ignore_narrator_tracks"} <= set(saved)


def variable(initial: str) -> Any:
    state = {"value": initial}
    return SimpleNamespace(get=lambda: state["value"], set=lambda x: state.update(value=x))


def test_quality_has_its_own_values_and_choice_for_only_the_audio() -> None:
    menu = Mock()
    app: Any = SimpleNamespace(
        content=variable("video"),
        quality=variable("720"),
        audio_quality=variable("compatible"),
        quality_menu=menu,
        content_controls=(),
    )
    app._quality_option = lambda: App._quality_option(app)
    app._show_quality = lambda: App._show_quality(app)
    video = ["Best available", "1080p", "720p", "480p"]
    audio = ["Most compatible (M4A)", "Best quality"]

    def shown_after(label: str) -> tuple[list[str], str]:
        App._content_changed(app, label)
        return menu.configure.call_args.kwargs["values"], menu.set.call_args.args[0]

    assert shown_after("Audio only") == (audio, "Most compatible (M4A)")
    App._quality_changed(app, "Best quality")
    assert (app.quality.get(), app.audio_quality.get()) == ("720", "best")
    assert shown_after("Subtitles only") == (video, "720p")
    assert shown_after("Video") == (video, "720p")
    App._quality_changed(app, "480p")
    assert (app.quality.get(), app.audio_quality.get()) == ("480", "best")
    assert shown_after("Audio only") == (audio, "Best quality")
    assert shown_after("Video") == (video, "480p")


def test_every_quality_has_a_label() -> None:
    assert set(VIDEO_QUALITY_LABELS) == set(QUALITY)
    assert set(AUDIO_QUALITY_LABELS) == set(VIDEO_AUDIO_QUALITY_LABELS) == set(AUDIO_QUALITIES)
