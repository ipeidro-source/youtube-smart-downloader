"""Downloads of only the subtitles, with simulated requests and without real waits."""

import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import (
    AUTOMATIC_SUBTITLES_LABEL,
    SUBTITLES,
    Preferences,
    missing_subtitles_reason,
)
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import archive_languages, archive_video, publish_file

IDS = ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")
LINKS = [f"https://www.youtube.com/watch?v={video_id}" for video_id in IDS]
STEM = f"Sample [{IDS[0]}]"
TOO_MANY = "HTTP Error 429: Too Many Requests"
NOT_FOUND = "HTTP Error 404: Not Found"
CUES = "1\n00:00:00,500 --> 00:00:01,500\nCROSSING\n\n2\n00:00:05,000 --> 00:00:06,000\nLATER ñ\n"
PREFS = Preferences(
    content=SUBTITLES,
    subtitle_languages=("es", "en"),
    playlist_subfolder=False,
    video_pause_seconds=0,
)


class Job:
    """An engine whose requests are simulated and whose waits are only recorded."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.status = Mock()
        self.engine = DownloadEngine(self.status, Mock())
        self.waits: list[int] = []
        self.inspected: list[str] = []
        self.requested: list[str] = []
        self.errors: dict[str, list[str]] = {}
        self.texts: dict[str, str] = {}
        self.unconverted: set[str] = set()
        self.before_request: Callable[[str], None] = lambda language: None
        self.metadata: dict[str, Any] = {
            "title": "Sample",
            "duration": 10,
            # Without audio, so the requested languages do not exist.
            "formats": [{"format_id": "137", "vcodec": "avc1", "acodec": "none", "height": 1080}],
            "subtitles": {x: [{"url": "https://example.org", "ext": "vtt"}] for x in ("es", "en")},
            "automatic_captions": {"fr": [{"url": "https://example.org", "ext": "vtt"}]},
        }
        monkeypatch.setattr(self.engine, "missing_tools", lambda: [])
        monkeypatch.setattr(self.engine.cancel_event, "wait", self.wait)
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def wait(self, seconds: float) -> bool:
        self.waits.append(int(seconds))
        return False

    def run(self, command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        self.engine.runner.check_cancelled()
        # Without it, yt-dlp can request a part of the media.
        assert "--skip-download" in command and "--no-check-formats" in command
        if "--dump-single-json" in command:
            self.inspected.append(command[-1])
            return json.dumps({"id": command[-1][-11:], **self.metadata})
        language = command[command.index("--sub-langs") + 1]
        self.before_request(language)
        self.requested.append(language)
        if self.errors.get(language):
            error = f"WARNING: Unable to download subtitles: {self.errors[language].pop(0)}"
            on_line(error)
            return error
        name = command[command.index("-o") + 1].removesuffix(".%(ext)s")
        folder = Path(command[command.index("-P") + 1])
        extension = "vtt" if language in self.unconverted else "srt"
        text = self.texts.get(language, CUES)
        (folder / f"{name}.{language}.{extension}").write_text(text, encoding="utf-8")
        return ""

    def messages(self) -> str:
        return "\n".join(str(call.args[0]) for call in self.status.call_args_list)


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch) -> Job:
    return Job(monkeypatch)


def results(item: dict[str, Any]) -> dict[str, str]:
    return {x["language"]: x["status"] for x in item["subtitle_files"]}


def archive(folder: Path) -> list[str]:
    return (folder / ".ytsd-subtitles.txt").read_text(encoding="utf-8").splitlines()


def assert_no_temporary_data(folder: Path) -> None:
    assert not list(folder.glob(".ytsd-work/*"))


def test_each_language_is_saved_without_the_video(job: Job, tmp_path: Path) -> None:
    # The video has no audio in the requested languages.
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["state"] == "completed" and report["content"] == "subtitles"
    assert report["downloaded"] == ["Sample: es, en (SRT)"] and not report["incomplete"]
    for language in ("es", "en"):
        assert (tmp_path / f"{STEM}.{language}.srt").read_text(encoding="utf-8") == CUES
    assert results(report["items"][0]) == {"es": "saved", "en": "saved"}
    assert not (tmp_path / ".ytsd-video.txt").exists()
    assert_no_temporary_data(tmp_path)
    assert json.loads(Path(report["report_path"]).read_text(encoding="utf-8")) == report


def test_name_has_the_label_of_the_subtitle(job: Job, tmp_path: Path) -> None:
    job.metadata["subtitles"] = {"es-419": job.metadata["subtitles"]["es"]}
    prefs = replace(PREFS, subtitle_languages=("es",))
    job.engine.download([DownloadRequest(LINKS[0], TimeRange(1, 4))], tmp_path, False, prefs)
    saved = tmp_path / f"001 - Sample [1-4s] [{IDS[0]}].es-419.srt"
    assert saved.read_text(encoding="utf-8") == "1\n00:00:00,000 --> 00:00:00,500\nCROSSING\n"


def test_automatic_subtitle_is_reported_as_automatic(job: Job, tmp_path: Path) -> None:
    prefs = replace(PREFS, subtitle_languages=("fr",), automatic_subtitles=True)
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    assert report["items"][0]["subtitle_files"][0]["source"] == "automatic_captions"
    assert "Subtitles: fr (automatic)" in job.messages()
    assert archive(tmp_path) == [f"youtube {IDS[0]} fr"]


def test_existing_file_is_kept_and_not_requested(job: Job, tmp_path: Path) -> None:
    existing = tmp_path / f"{STEM}.es.srt"
    existing.write_text("user file", encoding="utf-8")
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert existing.read_text(encoding="utf-8") == "user file"
    assert job.requested == ["en"]
    assert results(report["items"][0]) == {"es": "existing", "en": "saved"}
    assert f"Already in the folder, not changed: {existing.name}" in job.messages()

    job.requested.clear()
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert not job.requested
    assert report["existing"] == ["Sample"] and report["state"] == "completed"
    assert not report["downloaded"] and not report["archived"]
    assert results(report["items"][0]) == {"es": "existing", "en": "archived"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]

    # Without a record, a deleted file is downloaded once and recorded.
    existing.unlink()
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert job.requested == ["es"] and report["downloaded"]
    assert archive(tmp_path) == [f"youtube {IDS[0]} en", f"youtube {IDS[0]} es"]


def test_file_that_appears_during_the_download_is_kept(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    existing = tmp_path / f"{STEM}.es.srt"

    def publish(source: Path, destination: Path) -> None:
        if destination == existing:
            destination.write_text("user file", encoding="utf-8")
        publish_file(source, destination)

    monkeypatch.setattr("youtube_smart_downloader.engine.publish_file", publish)
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert existing.read_text(encoding="utf-8") == "user file"
    assert results(report["items"][0]) == {"es": "existing", "en": "saved"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]
    assert_no_temporary_data(tmp_path)


def test_deleted_file_is_not_downloaded_again(job: Job, tmp_path: Path) -> None:
    job.engine.download(LINKS[0], tmp_path, False, PREFS)
    for path in tmp_path.glob("*.srt"):
        path.unlink()
    job.requested.clear()
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["archived"] == ["Sample"] and not report["existing"]
    assert results(report["items"][0]) == {"es": "archived", "en": "archived"}
    assert not job.requested and not list(tmp_path.glob("*.srt"))


def test_archived_entry_of_a_list_is_not_requested(job: Job, tmp_path: Path) -> None:
    archive_languages(tmp_path, SUBTITLES, IDS[0], None, ("es", "en"))
    archive_languages(tmp_path, SUBTITLES, IDS[1], None, ("es",))
    archive_languages(tmp_path, SUBTITLES, IDS[2], TimeRange(1, 2), ("es", "en"))
    prefs = replace(PREFS, video_pause_seconds=5)
    report = job.engine.download(LINKS, tmp_path, False, prefs)
    # The first one has neither a request nor a pause.
    assert job.inspected == LINKS[1:] and job.waits == [5]
    assert job.requested == ["en", "es", "en"]
    assert [results(x) for x in report["items"]] == [
        {"es": "archived", "en": "archived"},
        {"es": "archived", "en": "saved"},
        {"es": "saved", "en": "saved"},
    ]
    assert len(report["archived"]) == 1 and len(report["downloaded"]) == 2


def test_whole_video_and_fragments_are_archived_independently(job: Job, tmp_path: Path) -> None:
    requests = [DownloadRequest(LINKS[0], x) for x in (TimeRange(0, 4), None, TimeRange(0, 6))]
    for request in requests:
        assert job.engine.download(request, tmp_path, False, PREFS)["downloaded"]
    assert len(archive(tmp_path)) == 6
    for request in requests:
        assert job.engine.download(request, tmp_path, False, PREFS)["archived"]


def test_two_requests_with_one_file_are_both_archived(job: Job, tmp_path: Path) -> None:
    job.metadata["subtitles"] = {"es-419": job.metadata["subtitles"]["es"]}
    prefs = replace(PREFS, subtitle_languages=("es", "es-419"))
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    assert results(report["items"][0]) == {"es-419": "saved"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es", f"youtube {IDS[0]} es-419"]


def test_archived_language_that_the_video_lost_is_not_missing(job: Job, tmp_path: Path) -> None:
    archive_languages(tmp_path, SUBTITLES, IDS[0], None, ("fr",))
    prefs = replace(PREFS, subtitle_languages=("fr", "de"))
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    item = report["items"][0]
    assert results(item) == {"fr": "archived", "de": "unavailable"}
    assert item["missing_subtitles"] == ["de"]
    assert report["archived"] and not report["omitted"] and not job.requested


def test_archive_that_cannot_be_written_is_a_warning(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = Mock(side_effect=PermissionError(13, "Permission denied", str(tmp_path)))
    monkeypatch.setattr("youtube_smart_downloader.engine.archive_languages", failure)
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["downloaded"] and not report["incomplete"]
    assert "could not record the subtitles as downloaded: Permission denied" in job.messages()


@pytest.mark.parametrize("queue", [True, False])
@pytest.mark.parametrize("time_range", [None, TimeRange(0, 4)])
def test_archive_of_videos_neither_prevents_the_download_nor_changes(
    job: Job, tmp_path: Path, queue: bool, time_range: TimeRange | None
) -> None:
    if time_range:
        archive_video(tmp_path, IDS[0], time_range)
    else:
        archive_video(tmp_path, IDS[0])
    archives = {path: path.read_bytes() for path in tmp_path.iterdir()}
    request = DownloadRequest(LINKS[0], time_range)
    report = job.engine.download([request] if queue else request, tmp_path, False, PREFS)
    assert report["downloaded"] and not report["archived"]
    assert archives and all(path.read_bytes() == data for path, data in archives.items())


def test_one_failed_language_does_not_lose_the_others(job: Job, tmp_path: Path) -> None:
    job.errors["es"] = [NOT_FOUND]
    prefs = replace(PREFS, subtitle_languages=("es", "en", "fr"))
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    assert report["downloaded"] and not report["failed"]
    assert report["incomplete"] == ["Sample: es (HTTP error 404)"]
    item = report["items"][0]
    assert results(item) == {"es": "failed", "en": "saved", "fr": "unavailable"}
    assert item["missing_subtitles"] == ["fr"]
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]
    assert "es not saved: HTTP error 404" in job.messages()
    assert "unavailable subtitles: fr" in job.messages()


@pytest.mark.parametrize("problem", ["unconverted", "timing", "encoding"])
def test_conversion_failure_only_affects_its_language(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, problem: str
) -> None:
    if problem == "unconverted":
        job.unconverted.add("es")
    elif problem == "timing":
        job.texts["es"] = "1\ninvalid --> invalid\nHello\n"
    else:
        original = job.engine._request_subtitle

        def request(*args: Any, **kwargs: Any) -> str:
            reason = original(*args, **kwargs)
            if args[2]["language"] == "es":
                args[4].write_bytes(CUES.encode("latin-1"))
            return reason

        monkeypatch.setattr(job.engine, "_request_subtitle", request)
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert results(report["items"][0]) == {"es": "failed", "en": "saved"}
    assert "es (it could not be converted to SRT)" in report["incomplete"][0]
    assert [path.name for path in tmp_path.glob("*.srt")] == [f"{STEM}.en.srt"]


def test_disk_failure_has_no_private_path(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = PermissionError(13, "Permission denied", str(tmp_path / "private"))
    monkeypatch.setattr(
        "youtube_smart_downloader.engine.publish_file", Mock(side_effect=[failure, None])
    )
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["incomplete"] == ["Sample: es (file error: Permission denied)"]
    assert report["downloaded"] == ["Sample: en (SRT)"]


@pytest.mark.parametrize("time_range", [None, TimeRange(7, 9)])
def test_subtitle_without_text_is_not_saved(
    job: Job, tmp_path: Path, time_range: TimeRange | None
) -> None:
    if not time_range:
        job.texts = {"es": "", "en": "1\n00:00:00,000 --> 00:00:01,000\n\n"}
    request = DownloadRequest(LINKS[0], time_range)
    report = job.engine.download(request, tmp_path, False, PREFS)
    reason = "it has no text in the range" if time_range else "it has no text"
    assert f"es ({reason}), en ({reason})" in report["failed"][0]
    assert not list(tmp_path.glob("*.srt"))


@pytest.mark.parametrize("duration,time_range", [(10, TimeRange(20)), (None, TimeRange(1, 2))])
def test_invalid_range_fails_before_requesting_subtitles(
    job: Job, tmp_path: Path, duration: int | None, time_range: TimeRange
) -> None:
    job.metadata["duration"] = duration
    report = job.engine.download(DownloadRequest(LINKS[0], time_range), tmp_path, False, PREFS)
    assert report["failed"] and not job.requested


def test_active_live_stream_fails(job: Job, tmp_path: Path) -> None:
    job.metadata["is_live"] = True
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert "live stream" in report["failed"][0] and not job.requested


def test_video_without_the_languages_is_skipped_with_the_reason(job: Job, tmp_path: Path) -> None:
    prefs = replace(PREFS, subtitle_languages=("fr",))
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    assert not report["failed"] and not job.requested
    (reason,) = report["omitted"]
    assert "Its published subtitles are: English (no region), Spanish (no region)." in reason
    assert AUTOMATIC_SUBTITLES_LABEL in reason
    assert results(report["items"][0]) == {"fr": "unavailable"}


def test_reason_without_any_subtitle() -> None:
    prefs = replace(PREFS, subtitle_languages=("fr",))
    assert missing_subtitles_reason({}, prefs) == (
        "This video has no French subtitles. It has no published subtitles."
    )
    automatic = {"automatic_captions": {"de": [{"url": "https://example.org", "ext": "vtt"}]}}
    assert AUTOMATIC_SUBTITLES_LABEL not in missing_subtitles_reason(automatic, prefs)


def test_temporary_limit_is_waited_for_once(job: Job, tmp_path: Path) -> None:
    job.errors["es"] = [TOO_MANY]
    report = job.engine.download(LINKS[0], tmp_path, False, replace(PREFS, retry_wait_seconds=120))
    assert job.waits == [120] and job.requested == ["es", "es", "en"]
    assert results(report["items"][0]) == {"es": "saved", "en": "saved"}


@pytest.mark.parametrize("valid", [True, False])
def test_limit_on_one_language_does_not_stop_the_list(
    job: Job, tmp_path: Path, valid: bool
) -> None:
    job.errors["es"] = [TOO_MANY] * 2
    if not valid:
        # YouTube delivered it, so the limit does not affect everything.
        job.texts["en"] = ""
    report = job.engine.download(LINKS[:2], tmp_path, False, PREFS)
    assert len(job.inspected) == 2 and len(job.waits) == 1
    assert not report["not_processed"]
    # Without a valid text, the first video fails and the second one lacks that language.
    assert len(report["incomplete"]) == 1
    assert len(report["failed"]) == (0 if valid else 1)


def test_limit_on_every_language_stops_the_list(job: Job, tmp_path: Path) -> None:
    for language in PREFS.subtitle_languages:
        # Without a record, so the video is inspected.
        (tmp_path / f"001 - {STEM}.{language}.srt").write_text(CUES, encoding="utf-8")
    job.errors = {"es": [TOO_MANY] * 2, "en": [TOO_MANY]}
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert job.requested == ["es", "es", "en"] and len(job.waits) == 1
    assert report["state"] == "stopped" and report["not_processed"] == [LINKS[2]]
    assert len(report["existing"]) == len(report["failed"]) == 1
    assert "Try again later" in report["error"]
    assert "es (too many requests, HTTP 429), en (too many requests" in report["error"]

    # Only what is neither archived nor in the folder is requested.
    job.inspected.clear()
    job.requested.clear()
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert job.inspected == LINKS and job.requested == ["es", "en"] * 2
    assert report["state"] == "completed"

    job.inspected.clear()
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert job.inspected == LINKS[:1] and len(report["archived"]) == 2


@pytest.mark.parametrize("archived", [True, False])
def test_limit_with_the_other_language_obtained_before_stops_the_list(
    job: Job, tmp_path: Path, archived: bool
) -> None:
    if archived:
        archive_languages(tmp_path, SUBTITLES, IDS[0], None, ("en",))
    else:
        (tmp_path / f"001 - {STEM}.en.srt").write_text(CUES, encoding="utf-8")
    job.errors["es"] = [TOO_MANY] * 2
    report = job.engine.download(LINKS[:2], tmp_path, False, PREFS)
    assert report["state"] == "stopped" and len(job.inspected) == 1


def test_cancellation_keeps_the_saved_files(job: Job, tmp_path: Path) -> None:
    def cancel(language: str) -> None:
        if language == "en":
            job.engine.cancel()
            raise Cancelled()

    job.before_request = cancel
    with pytest.raises(Cancelled):
        job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert [path.name for path in tmp_path.glob("*.srt")] == [f"{STEM}.es.srt"]
    report = job.engine.report
    assert report and report["state"] == "cancelled"
    assert report["items"][0]["status"] == "cancelled"
    assert results(report["items"][0]) == {"es": "saved", "en": "not_processed"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es"]
    assert_no_temporary_data(tmp_path)


def test_temporary_data_that_cannot_be_deleted_is_a_warning(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "rmtree", Mock(side_effect=PermissionError("in use")))
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["downloaded"]
    assert "WARNING: could not delete temporary files" in job.messages()


def test_preferences_need_a_subtitle_language() -> None:
    with pytest.raises(ValueError, match="at least one subtitle language"):
        replace(PREFS, subtitle_languages=()).validate()
    with pytest.raises(ValueError, match="content"):
        replace(PREFS, content="other").validate()
