import copy
import json
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import MAX_NAME_LENGTH, Preferences
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.processes import ProcessRunner
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import archive_video

URL = "https://www.youtube.com/watch?v=abcdefghijk"
METADATA: dict[str, Any] = {
    "id": "abcdefghijk",
    "title": "Sample",
    "duration": 10,
    "formats": [
        {"format_id": "137", "vcodec": "avc1", "acodec": "none", "height": 1080},
        {"format_id": "251-es", "vcodec": "none", "acodec": "opus", "language": "es", "abr": 128},
        {
            "format_id": "251-en",
            "vcodec": "none",
            "acodec": "opus",
            "language": "en",
            "format_note": "English (original)",
        },
    ],
}


def mocked(value: object) -> Mock:
    """Give access to the mock that replaces a part of a real object."""
    assert isinstance(value, Mock)
    return value


def mp4_preferences(**kwargs: Any) -> Preferences:
    # These regression fixtures exercise the original MP4 download/recovery path.
    # test_limits.py covers the pauses, with a simulated clock.
    return Preferences(container="mp4", video_pause_seconds=0, **kwargs)


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> DownloadEngine:
    instance = DownloadEngine(Mock(), Mock())
    monkeypatch.setattr(instance, "missing_tools", lambda: [])
    monkeypatch.setattr(instance, "_metadata", Mock(return_value=copy.deepcopy(METADATA)))
    return instance


def fake_download(arguments: list[str], **kwargs: Any) -> str:
    directory = Path(arguments[arguments.index("-P") + 1])
    source = json.loads(
        Path(arguments[arguments.index("--load-info-json") + 1]).read_text(encoding="utf-8")
    )
    (directory / (source["id"] + ".mp4")).write_bytes(b"fixture")
    return ""


def test_clips_have_separate_archive_names_workdirs_and_expected_duration(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    archive_video(tmp_path, "abcdefghijk")
    calls = []

    def run(arguments: list[str], **kwargs: Any) -> str:
        calls.append(arguments)
        assert "--force-keyframes-at-cuts" not in arguments
        return fake_download(arguments)

    verify = Mock()
    monkeypatch.setattr(engine, "_run", run)
    monkeypatch.setattr(engine, "_verify_media", verify)
    prefs = mp4_preferences(playlist_subfolder=False)
    requests = [DownloadRequest(URL, TimeRange(1, 4)), DownloadRequest(URL, TimeRange(4))]
    report = engine.download(requests, tmp_path, False, prefs)
    assert len(report["downloaded"]) == 2
    assert [args[args.index("--download-sections") + 1] for args in calls] == ["*1-4", "*4-inf"]
    assert calls[0][calls[0].index("-P") + 1] != calls[1][calls[1].index("-P") + 1]
    assert [call.args[1] for call in verify.call_args_list] == [3, 6]
    assert all(call.kwargs == {"clip": True} for call in verify.call_args_list)
    assert report["items"][0]["time_range"] == {"start": 1, "end": 4}
    assert "1-4s" in report["items"][0]["output"]
    assert (tmp_path / ".ytsd-video.txt").read_text().splitlines() == [
        "youtube abcdefghijk",
        "youtube abcdefghijk 1-4",
        "youtube abcdefghijk 4-inf",
    ]
    again = engine.download(requests, tmp_path, False, prefs)
    assert len(again["archived"]) == 2 and len(calls) == 2


@pytest.mark.parametrize("as_list", [False, True])
def test_clips_of_a_video_with_a_long_title_keep_their_range(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, as_list: bool
) -> None:
    title = "x" * MAX_NAME_LENGTH
    mocked(engine._metadata).return_value.update(title=title, duration=40)
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", Mock())
    prefs = mp4_preferences(playlist_subfolder=False)
    requests = [DownloadRequest(URL, TimeRange(0, 10)), DownloadRequest(URL, TimeRange(20, 30))]
    if as_list:
        reports = [engine.download(requests, tmp_path, False, prefs)]
    else:
        reports = [engine.download(request, tmp_path, False, prefs) for request in requests]
    assert not any(report["failed"] for report in reports)
    items = [item for report in reports for item in report["items"]]
    assert [item["title"] for item in items] == [title, title]
    prefixes = ["001 - ", "002 - "] if as_list else ["", ""]
    expected = [
        f"{prefix}{'x' * (MAX_NAME_LENGTH - len(suffix))}{suffix} [abcdefghijk].mp4"
        for prefix, suffix in zip(prefixes, (" [0-10s]", " [20-30s]"), strict=True)
    ]
    assert [Path(item["output"]).name for item in items] == expected
    assert sorted(path.name for path in tmp_path.glob("*.mp4")) == sorted(expected)


def test_clip_does_not_archive_full_video(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", Mock())
    prefs = mp4_preferences(playlist_subfolder=False)
    report = engine.download(DownloadRequest(URL, TimeRange(1, 4)), tmp_path, False, prefs)
    assert report["downloaded"]
    assert (tmp_path / ".ytsd-video.txt").read_text() == "youtube abcdefghijk 1-4\n"
    report = engine.download(URL, tmp_path, False, prefs)
    assert report["downloaded"] and not report["archived"]


@pytest.mark.parametrize(
    "duration,time_range",
    [
        (None, TimeRange(1)),
        (0, TimeRange(1)),
        (float("nan"), TimeRange(1)),
        (10, TimeRange(10)),
        (10, TimeRange(0, 11)),
    ],
)
def test_invalid_clip_bounds_fail_before_downloading(
    engine: DownloadEngine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    duration: float | None,
    time_range: TimeRange,
) -> None:
    mocked(engine._metadata).return_value["duration"] = duration
    run = Mock()
    monkeypatch.setattr(engine, "_run", run)
    report = engine.download(DownloadRequest(URL, time_range), tmp_path, False, mp4_preferences())
    assert report["failed"] and not report["downloaded"]
    assert report["items"][0]["time_range"]["start"] == time_range.start
    run.assert_not_called()


def test_invalid_clip_does_not_stop_batch(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", Mock())
    report = engine.download(
        [DownloadRequest(URL, TimeRange(10)), DownloadRequest(URL, TimeRange(1, 3))],
        tmp_path,
        False,
        mp4_preferences(),
    )
    assert len(report["failed"]) == len(report["downloaded"]) == 1


def test_playlist_range_rejected(engine: DownloadEngine, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Playlists"):
        engine.download(DownloadRequest(URL, TimeRange(1)), tmp_path, True, mp4_preferences())


def test_failed_metadata_keeps_requested_range_in_report(
    engine: DownloadEngine, tmp_path: Path
) -> None:
    mocked(engine._metadata).side_effect = RuntimeError("Unavailable video")
    report = engine.download(
        DownloadRequest(URL, TimeRange(1, 3)), tmp_path, False, mp4_preferences()
    )
    assert report["items"][0]["time_range"] == {"start": 1, "end": 3}


@pytest.mark.parametrize("duration,expected,valid", [(3, 1, True), (10, 1, False), (1, 10, False)])
def test_clip_verification_tolerates_fast_cuts_but_rejects_wrong_duration(
    engine: DownloadEngine, tmp_path: Path, duration: int, expected: int, valid: bool
) -> None:
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"fixture")
    engine.runner.run = Mock(  # type: ignore[method-assign]
        return_value=json.dumps(
            {
                "streams": [{"codec_type": "video"}, {"codec_type": "audio"}],
                "format": {"duration": duration, "format_name": "mov,mp4"},
            }
        )
    )
    if valid:
        engine._verify_media(path, expected, clip=True)
    else:
        with pytest.raises(RuntimeError):
            engine._verify_media(path, expected, clip=True)


def test_success_requires_validation_before_archive(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)

    def verify(path: Path, duration: float) -> None:
        assert path.read_bytes() == b"fixture"
        assert not (tmp_path / ".ytsd-video.txt").exists()

    monkeypatch.setattr(engine, "_verify_media", verify)
    report = engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert len(report["downloaded"]) == 1
    assert report["state"] == "completed"
    assert (tmp_path / "Sample [abcdefghijk].mp4").read_bytes() == b"fixture"
    assert "youtube abcdefghijk" in (tmp_path / ".ytsd-video.txt").read_text()
    assert json.loads(Path(report["report_path"]).read_text(encoding="utf-8")) == report


@pytest.mark.parametrize("failure", ["process", "probe", "missing_output"])
def test_failures_are_not_archived(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failure: str
) -> None:
    def run(arguments: list[str], **kwargs: Any) -> str:
        if failure == "process":
            raise RuntimeError("Postprocessing failed")
        return fake_download(arguments) if failure == "probe" else ""

    monkeypatch.setattr(engine, "_run", run)
    if failure == "probe":
        monkeypatch.setattr(engine, "_verify_media", Mock(side_effect=RuntimeError("invalid")))
    report = engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert report["state"] == "completed_with_errors"
    assert report["failed"] and not report["downloaded"]
    assert not (tmp_path / ".ytsd-video.txt").exists()
    assert not list(tmp_path.glob("*.mp4"))


def test_archived_video_is_not_claimed_as_a_new_download(
    engine: DownloadEngine, tmp_path: Path
) -> None:
    archive_video(tmp_path, "abcdefghijk")
    report = engine.download(
        URL, tmp_path, False, mp4_preferences(language="es-ES", playlist_subfolder=False)
    )
    assert report["archived"] == ["Sample"]
    assert not report["downloaded"]
    assert "verified" not in report["items"][0]


def test_cancelled_before_start_never_fetches_metadata(
    engine: DownloadEngine, tmp_path: Path
) -> None:
    engine.cancel()
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    mocked(engine._metadata).assert_not_called()
    assert engine.report
    saved = json.loads(Path(engine.report["report_path"]).read_text(encoding="utf-8"))
    assert saved["state"] == "cancelled"


def test_cancel_keeps_previous_results_and_session_reports(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def metadata(url: str, flat: bool = False) -> dict[str, Any]:
        if flat:
            return {"entries": [{"url": URL}, {"url": URL}]}
        return copy.deepcopy(METADATA)

    monkeypatch.setattr(engine, "_metadata", metadata)
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    engine.progress = lambda *args: engine.cancel()
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, True, mp4_preferences(playlist_subfolder=False))
    assert engine.report
    first_path = Path(engine.report["report_path"])
    report = json.loads(first_path.read_text(encoding="utf-8"))
    assert report["state"] == "cancelled" and len(report["downloaded"]) == 1
    # A new job preserves the report of the cancelled session.
    other = DownloadEngine(Mock(), Mock())
    monkeypatch.setattr(other, "missing_tools", lambda: ["fixture"])
    with pytest.raises(RuntimeError):
        other.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert json.loads(first_path.read_text(encoding="utf-8"))["state"] == "cancelled"


def test_invalid_playlist_entries_do_not_abort_remaining_items(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def metadata(url: str, flat: bool = False) -> dict[str, Any]:
        if flat:
            return {"entries": [None, {"id": "invalid"}, {"url": URL}]}
        return copy.deepcopy(METADATA)

    monkeypatch.setattr(engine, "_metadata", metadata)
    report = engine.download(
        URL, tmp_path, True, mp4_preferences(language="es-ES", playlist_subfolder=False)
    )
    assert len(report["failed"]) == 2 and len(report["omitted"]) == 1
    assert mocked(engine.progress).call_args.args == (3, 3, "100%")


def test_fallback_does_not_verify_requested_language(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    report = engine.download(
        URL, tmp_path, False, mp4_preferences(language="es-ES", missing="fallback")
    )
    item = report["items"][0]
    assert item["audio_language"] == "en"
    assert item["fallback"] and not item["verified"]


def test_resume_workdir_survives_title_and_index_changes(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    directories = []

    def run(arguments: list[str], **kwargs: Any) -> None:
        directories.append(arguments[arguments.index("-P") + 1])
        raise Cancelled()

    monkeypatch.setattr(engine, "_run", run)
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    mocked(engine._metadata).return_value["title"] = "Changed title"
    # A fresh engine is required only if its cancellation event was set.
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert directories[0] == directories[1]


def test_valid_staged_result_recovers_without_redownloading(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", Mock(side_effect=Cancelled()))
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    run = Mock(side_effect=AssertionError("should reuse staged output"))
    monkeypatch.setattr(engine, "_run", run)
    assert engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))[
        "downloaded"
    ]
    run.assert_not_called()


def test_invalid_staged_result_is_regenerated(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", Mock(side_effect=Cancelled()))
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    verify = Mock(side_effect=[RuntimeError("truncated"), None])
    monkeypatch.setattr(engine, "_verify_media", verify)
    assert engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))[
        "downloaded"
    ]
    assert verify.call_count == 2


def test_existing_user_file_is_never_overwritten(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    destination = tmp_path / "Sample [abcdefghijk].mp4"
    destination.write_bytes(b"user file")
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    assert engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))[
        "failed"
    ]
    assert destination.read_bytes() == b"user file"
    assert not (tmp_path / ".ytsd-video.txt").exists()


def test_yt_dlp_does_not_load_external_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock(return_value='WARNING: fixture\n{"id":"abcdefghijk"}')
    actual = DownloadEngine(Mock(), Mock())
    monkeypatch.setattr(actual.runner, "run", run)
    assert actual._metadata(URL)["id"] == "abcdefghijk"
    assert "--ignore-config" in run.call_args.args[0]


def test_download_uses_the_inspected_tracks_without_reextracting(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def run(arguments: list[str], **kwargs: Any) -> str:
        assert URL not in arguments
        snapshot = json.loads(
            Path(arguments[arguments.index("--load-info-json") + 1]).read_text(encoding="utf-8")
        )
        assert {track["format_id"] for track in snapshot["formats"]} == {"137", "251-es"}
        assert snapshot["formats"][1]["language"] == "es"
        assert "requested_formats" not in snapshot and "_filename" not in snapshot
        return fake_download(arguments)

    mocked(engine._metadata).return_value.update(
        requested_formats=[METADATA["formats"][-1]], _filename="old.mp4"
    )
    monkeypatch.setattr(engine, "_run", run)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    assert engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))[
        "downloaded"
    ]
    assert mocked(engine._metadata).call_count == 1


def test_txt_queue_has_one_ordered_report_and_numbered_outputs(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    links = [URL, "https://www.youtube.com/watch?v=12345678901"]

    def metadata(url: str, **kwargs: Any) -> dict[str, Any]:
        result = copy.deepcopy(METADATA)
        result["id"] = url[-11:]
        return result

    monkeypatch.setattr(engine, "_metadata", metadata)
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    report = engine.download(links, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert len(report["downloaded"]) == 2
    assert [item["url"] for item in report["items"]] == links
    assert (tmp_path / "001 - Sample [abcdefghijk].mp4").exists()
    assert (tmp_path / "002 - Sample [12345678901].mp4").exists()
    assert len(list((tmp_path / "download-reports").iterdir())) == 1
    assert mocked(engine.progress).call_args.args == (2, 2, "100%")


def test_batch_cancellation_keeps_previous_results(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    engine.progress = lambda *args: engine.cancel()
    with pytest.raises(Cancelled):
        engine.download([URL, URL], tmp_path, False, mp4_preferences(playlist_subfolder=False))
    assert engine.report and engine.report["state"] == "cancelled"
    assert len(engine.report["downloaded"]) == 1


def test_reports_keep_ids_and_add_readable_metadata(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mocked(engine._metadata).return_value["formats"][0].update(
        width=1920, height=1080, fps=30, ext="mp4"
    )
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    report = engine.download(URL, tmp_path, False, mp4_preferences(playlist_subfolder=False))
    item = report["items"][0]
    assert item["video_format"] == "137" and item["audio_format"] == "251-es"
    assert item["video_details"]["description"] == "1920x1080 | 30 fps | H.264"
    assert "Spanish" in item["audio_details"]["description"]
    assert "Opus" in item["audio_details"]["description"]


@pytest.mark.parametrize(
    "kind,name", [("video", "Sample"), ("playlist", "My playlist"), ("txt", "My links")]
)
@pytest.mark.parametrize("enabled", [True, False])
def test_subfolder_follows_input_name_for_all_sources(
    engine: DownloadEngine,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
    name: str,
    enabled: bool,
) -> None:
    def metadata(url: str, flat: bool = False) -> dict[str, Any]:
        return (
            {"title": "My playlist", "entries": [{"url": URL}]} if flat else copy.deepcopy(METADATA)
        )

    monkeypatch.setattr(engine, "_metadata", metadata)
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    report = engine.download(
        [URL] if kind == "txt" else URL,
        tmp_path,
        kind == "playlist",
        mp4_preferences(playlist_subfolder=enabled),
        batch_name="My links" if kind == "txt" else None,
    )
    destination = tmp_path / name if enabled else tmp_path
    assert Path(report["directory"]) == destination
    assert len(report["downloaded"]) == 1
    assert Path(report["items"][0]["output"]).parent == destination
    assert (destination / ".ytsd-video.txt").is_file()
    assert Path(report["report_path"]).parent == tmp_path / "download-reports"
    assert [path.name for path in tmp_path.rglob("*report*.json")] == [
        Path(report["report_path"]).name
    ]
    assert not (tmp_path / name / name).exists()
    assert not list(destination.glob("*/Sample [abcdefghijk].mp4"))
    if not enabled:
        assert not (tmp_path / name).exists()


def test_subfolder_names_are_safe_on_windows(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mocked(engine._metadata).return_value["title"] = "CON"
    monkeypatch.setattr(engine, "_run", fake_download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args: None)
    report = engine.download(URL, tmp_path, False, mp4_preferences())
    assert Path(report["directory"]) == tmp_path / "_CON"
    assert report["downloaded"]


@pytest.mark.parametrize("ignored", [True, False])
def test_video_without_a_language_that_only_has_a_narrator(
    engine: DownloadEngine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ignored: bool
) -> None:
    metadata = mocked(engine._metadata).return_value
    audio = next(f for f in metadata["formats"] if f.get("vcodec") == "none")
    metadata["formats"].append({**audio, "format_id": "narrator", "language": "de-desc"})
    requested: list[list[str]] = []

    def download(args: list[str], **kwargs: Any) -> str:
        requested.append(args)
        return fake_download(args, **kwargs)

    monkeypatch.setattr(engine, "_run", download)
    monkeypatch.setattr(engine, "_verify_media", lambda *args, **kwargs: None)
    prefs = Preferences(
        audio_languages=("fr", "de", "es"), container="mp4", ignore_narrator_tracks=ignored
    )
    report = engine.download(URL, tmp_path, False, prefs)
    item = report["items"][0]
    messages = "\n".join(str(call.args[0]) for call in mocked(engine.status).call_args_list)
    if ignored:
        assert item["missing_audio"] == ["fr", "de"]
        assert (
            "unavailable audio: fr, de (Its narrator tracks are ignored. To use them, turn off "
            '"Ignore narrator tracks" in Advanced settings)' in messages
        )
    else:
        assert item["missing_audio"] == ["fr"] and "Ignore narrator" not in messages
    assert ("narrator" in [x["format_id"] for x in item["included_audio"]]) is not ignored

    report = engine.download(URL, tmp_path / "only", False, replace(prefs, audio_languages=("de",)))
    assert bool(report["omitted"]) is ignored
    if ignored:
        assert "The only German audio has a narrator" in report["omitted"][0]


@pytest.mark.parametrize("missing", ["skip", "fallback"])
def test_video_whose_original_audio_has_a_narrator(
    engine: DownloadEngine, tmp_path: Path, missing: str
) -> None:
    for track in mocked(engine._metadata).return_value["formats"]:
        if track.get("vcodec") == "none":
            track["language"] = "en-desc"
    prefs = Preferences(audio_languages=("fr",), missing=missing)
    report = engine.download(URL, tmp_path, False, prefs)
    assert "The only audio of the video has a narrator" in report["omitted"][0]
    # The setting only helps if the original audio is accepted.
    assert ("Ignore narrator tracks" in report["omitted"][0]) is (missing == "fallback")


def test_skipped_video_still_creates_its_named_folder(
    engine: DownloadEngine, tmp_path: Path
) -> None:
    report = engine.download(URL, tmp_path, False, mp4_preferences(language="es-ES"))
    assert (tmp_path / "Sample").is_dir()
    assert report["omitted"]
    assert Path(report["directory"]) == tmp_path / "Sample"
    # The track is generic Spanish: the video has audio, but not the requested one.
    reason = report["items"][0]["reason"]
    assert reason.startswith("This video has no Spanish (Spain) audio.")
    assert '"Spanish (any region)"' in reason
    assert report["omitted"] == [f"Sample: {reason}"]


def test_video_without_audio_tracks_keeps_its_reason(
    engine: DownloadEngine, tmp_path: Path
) -> None:
    metadata = copy.deepcopy(METADATA)
    del metadata["formats"][1:]
    mocked(engine._metadata).return_value = metadata
    report = engine.download(URL, tmp_path, False, mp4_preferences(language="es-ES"))
    assert report["items"][0]["reason"] == "No independent audio tracks"


CHALLENGE_WARNINGS = [
    'WARNING: [youtube] [jsc] Error solving n challenge request using "deno" provider',
    "WARNING: [youtube] abcdefghijk: n challenge solving failed: Some formats may be missing.",
]


class _FakeRunner(ProcessRunner):
    def __init__(self, lines: list[str], error: str | None) -> None:
        super().__init__(threading.Event())
        self.lines = lines
        self.error = error
        self.calls: list[tuple[list[str], bool]] = []

    def run(
        self,
        command: list[str],
        *,
        capture_all: bool = False,
        on_line: Callable[[str], None] | None = None,
        timeout: float | None = None,
    ) -> str:
        self.calls.append((command, capture_all))
        for line in self.lines:
            if on_line:
                on_line(line)
        if self.error:
            raise RuntimeError(self.error)
        return "\n".join(self.lines)


@pytest.mark.parametrize("json_output", [True, False])
def test_player_challenge_failure_explains_outdated_yt_dlp(json_output: bool) -> None:
    engine = DownloadEngine(Mock(), Mock())
    error = "yt-dlp failed: ERROR: [youtube] abcdefghijk: This video is not available"
    engine.runner = _FakeRunner(CHALLENGE_WARNINGS + ["ERROR: ..."], error)
    with pytest.raises(RuntimeError) as caught:
        engine._run(["--skip-download", URL], json_output=json_output)
    message = str(caught.value)
    assert message.startswith("yt-dlp could not solve YouTube's player challenge")
    assert "Update tools" in message
    # The original yt-dlp error is kept for diagnosis.
    assert message.endswith(error)


def test_unrelated_failures_keep_original_error() -> None:
    engine = DownloadEngine(Mock(), Mock())
    error = "yt-dlp failed: ERROR: [youtube] abcdefghijk: Private video"
    engine.runner = _FakeRunner(["WARNING: unrelated"], error)
    with pytest.raises(RuntimeError, match="^yt-dlp failed: ERROR: .*Private video$"):
        engine._run(["--skip-download", URL], json_output=True)


def test_recovered_challenge_warning_does_not_fail_successful_run() -> None:
    status = Mock()
    engine = DownloadEngine(status, Mock())
    engine.runner = _FakeRunner(CHALLENGE_WARNINGS + ["{}"], None)
    assert engine._run(["--skip-download", URL], json_output=True).endswith("{}")
    # Metadata runs stay silent in the status line, as before.
    status.assert_not_called()


def test_merge_failure_includes_the_ffmpeg_reason_without_private_data(tmp_path: Path) -> None:
    status = Mock()
    engine = DownloadEngine(status, Mock())
    final = "ERROR: Postprocessing: [info] Conversion failed!"
    runner = _FakeRunner(
        [
            f"[debug] ffmpeg command line: ffmpeg -i file:{tmp_path}/video.mp4",
            "[matroska @ 0x55d30c8f4280] [error] Can't write packet with unknown timestamp",
            f"[out#0 @ 0x55d30c87fe80] [error] Error writing {tmp_path}/video.temp.mkv",
            final,
        ],
        f"yt-dlp failed: {final}",
    )
    engine.runner = runner
    with pytest.raises(RuntimeError) as caught:
        engine._run(["-f", "v+a"], workdir=tmp_path)
    assert str(caught.value) == (
        "FFmpeg could not process the media: Can't write packet with unknown timestamp; "
        "Error writing video.temp.mkv. "
        "Details: yt-dlp failed: ERROR: Postprocessing: Conversion failed!"
    )
    assert "--verbose" in runner.calls[0][0]
    (shown,) = [call.args[0] for call in status.call_args_list]
    assert "unknown timestamp" in shown
    assert str(tmp_path) not in shown


def test_merge_reason_survives_a_second_attempt_of_yt_dlp(tmp_path: Path) -> None:
    engine = DownloadEngine(Mock(), Mock())
    engine.runner = _FakeRunner(
        [
            "[matroska @ 0x55d30c8f4280] [error] Can't write packet with unknown timestamp",
            "ERROR: Postprocessing: [info] Conversion failed!",
            "ERROR: [youtube] abcdefghijk: Requested format is not available",
        ],
        "yt-dlp failed: ERROR: [youtube] abcdefghijk: Requested format is not available",
    )
    with pytest.raises(RuntimeError) as caught:
        engine._run(["-f", "v+a"], workdir=tmp_path)
    message = str(caught.value)
    assert message.startswith("FFmpeg could not process the media: Can't write packet")
    assert "Conversion failed!" in message
    assert message.endswith("Requested format is not available")


def test_download_failure_is_not_attributed_to_ffmpeg(tmp_path: Path) -> None:
    engine = DownloadEngine(Mock(), Mock())
    error = "yt-dlp failed: ERROR: unable to download video data: HTTP Error 403: Forbidden"
    lines = [
        "[h264 @ 0x55d30c8f4280] [error] Damaged frame",
        error.removeprefix("yt-dlp failed: "),
    ]
    engine.runner = _FakeRunner(lines, error)
    with pytest.raises(RuntimeError, match="^yt-dlp failed: ERROR: unable to download .*$"):
        engine._run(["-f", "v+a"], workdir=tmp_path)


@pytest.mark.parametrize("challenge", [False, True])
def test_verbose_output_never_becomes_the_error(tmp_path: Path, challenge: bool) -> None:
    lines = [
        *(CHALLENGE_WARNINGS if challenge else []),
        '[debug] Invoking http downloader on "https://media.example/video?sig=SECRET"',
        f"[debug] ffmpeg command line: ffmpeg -i file:{tmp_path}/video.mp4",
    ]
    engine = DownloadEngine(Mock(), Mock())
    # Without an "ERROR:" line, the real runner uses the last lines of the output.
    engine.runner = _FakeRunner(lines, "yt-dlp failed: " + " ".join(lines))
    with pytest.raises(RuntimeError) as caught:
        engine._run(["-f", "v+a"], workdir=tmp_path)
    message = str(caught.value)
    assert message.endswith("yt-dlp failed: it stopped without reporting an error")
    assert message.startswith("yt-dlp could not solve") is challenge
    for private in ("SECRET", "://", str(tmp_path), "[debug]"):
        assert private not in message


def test_merge_reason_has_priority_over_a_later_player_challenge(tmp_path: Path) -> None:
    final = "ERROR: [youtube] abcdefghijk: This video is not available"
    engine = DownloadEngine(Mock(), Mock())
    engine.runner = _FakeRunner(
        [
            "[matroska @ 0x55d30c8f4280] [error] Can't write packet with unknown timestamp",
            "ERROR: Postprocessing: [info] Conversion failed!",
            *CHALLENGE_WARNINGS,
            final,
        ],
        f"yt-dlp failed: {final}",
    )
    with pytest.raises(RuntimeError) as caught:
        engine._run(["-f", "v+a"], workdir=tmp_path)
    message = str(caught.value)
    assert message.startswith("FFmpeg could not process the media: Can't write packet")
    assert message.endswith("This video is not available")
