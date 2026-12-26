"""UI lifecycle checks without creating a display or running an event loop."""

import queue
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.app import App, language_options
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
                "subfolder",
                "_log",
            )
        }
    )
    app.audio_languages = ["es"]
    app.subtitle_languages = []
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
        _install_missing=Mock(),
        _notice_shown=False,
        _refresh_tools_window=Mock(),
    )
    app._set_busy = lambda busy: App._set_busy(app, busy)
    app._set_tool_statuses = lambda *args: App._set_tool_statuses(app, *args)
    return app


@pytest.mark.parametrize("install", [True, False])
def test_missing_tools_block_download_and_offer_install_or_exit(
    monkeypatch: pytest.MonkeyPatch, install: bool
) -> None:
    ask = Mock(return_value=install)
    monkeypatch.setattr("youtube_smart_downloader.app.messagebox.askyesno", ask)
    app = tools_ui()
    App._tools_local(app, [ToolStatus(SPECS[2], error="Not found")], UpdateState())
    assert not app.tools_ready
    app.start_button.configure.assert_called_with(state="disabled")
    assert "ffprobe" in ask.call_args.args[1]
    if install:
        app._install_missing.assert_called_once_with()
        app._close.assert_not_called()
    else:
        app._close.assert_called_once()
        app._install_missing.assert_not_called()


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
        quality=value("best"),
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
        quality=value("best"),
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
    assert engine.download.call_args.args[3].playlist_subfolder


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
