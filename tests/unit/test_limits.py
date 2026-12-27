"""Limits of YouTube: recognition, retries, stopped queues and pauses, without real waits."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import Preferences
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.limits import (
    RETRY_WAIT,
    VIDEO_PAUSE,
    YouTubeBlocked,
    block_reason,
    subtitle_failure,
)
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import archive_clip, archive_video

IDS = ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")
LINKS = [f"https://www.youtube.com/watch?v={video_id}" for video_id in IDS]
BOT = (
    "yt-dlp failed: ERROR: [youtube] aaaaaaaaaaa: Sign in to confirm you\u2019re not a bot. "
    "Use --cookies-from-browser or --cookies for the authentication."
)
TOO_MANY = "yt-dlp failed: ERROR: unable to download video data: HTTP Error 429: Too Many Requests"
PREFS = Preferences(playlist_subfolder=False, container="mp4")


@pytest.mark.parametrize(
    "error",
    [
        BOT,
        BOT.replace("\u2019", "'"),
        "ERROR: [youtube] x: This content isn't available, try again later. The current session "
        "has been rate-limited by YouTube for up to an hour.",
        "ERROR: [youtube] x: Video unavailable. YouTube is requiring a captcha challenge before "
        "playback",
        "ERROR: [youtube:tab] x: Unable to download API page: HTTP Error 429: Too Many Requests",
    ],
)
def test_blocks_are_recognized_and_explained_without_cookies(error: str) -> None:
    message = str(YouTubeBlocked(block_reason(error)))
    assert block_reason(error)
    assert "Try again later" in message and "cookies" not in message.lower()


@pytest.mark.parametrize(
    "error",
    [
        "ERROR: [youtube] x: Sign in to confirm your age",
        "ERROR: [youtube] x: Private video",
        "ERROR: unable to download video data: HTTP Error 403: Forbidden",
    ],
)
def test_other_errors_are_not_blocks(error: str) -> None:
    assert not block_reason(error)


def test_subtitle_failures_have_no_urls() -> None:
    prefix = "WARNING: Unable to download video subtitles for 'es': "
    assert subtitle_failure(prefix + "HTTP Error 429: x") == "too many requests, HTTP 429"
    assert subtitle_failure(prefix + "HTTP Error 404: Not Found") == "HTTP error 404"
    assert subtitle_failure(prefix + "url: /api/timedtext?sig=secret") == "the download failed"


class Job:
    """An engine whose requests are simulated and whose waits are only recorded."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.status = Mock()
        self.engine = DownloadEngine(self.status, Mock())
        self.waits: list[int] = []
        self.inspected: list[str] = []
        self.media = 0
        self.errors: dict[str, list[str]] = {}
        self.media_errors: list[str] = []
        self.cancel_in_wait = False
        monkeypatch.setattr(self.engine, "missing_tools", lambda: [])
        monkeypatch.setattr(self.engine, "_verify_media", Mock())
        monkeypatch.setattr(self.engine.cancel_event, "wait", self.wait)
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def wait(self, seconds: float) -> bool:
        self.waits.append(int(seconds))
        return self.cancel_in_wait

    def run(self, command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        if "--dump-single-json" in command:
            url = command[-1]
            self.inspected.append(url)
            if self.errors.get(url):
                raise RuntimeError(self.errors[url].pop(0))
            if "playlist" in url:
                return json.dumps(
                    {"title": "List", "entries": [{"id": x, "title": x} for x in IDS]}
                )
            return json.dumps(metadata(url[-11:]))
        self.media += 1
        info = json.loads(
            Path(command[command.index("--load-info-json") + 1]).read_text(encoding="utf-8")
        )
        assert "webpage_url" not in info
        if self.media_errors:
            error = self.media_errors.pop(0)
            on_line(error.removeprefix("yt-dlp failed: "))
            raise RuntimeError(error)
        folder = Path(command[command.index("-P") + 1])
        (folder / f"{info['id']}.mp4").write_bytes(b"fixture")
        return ""

    def messages(self) -> str:
        return "\n".join(call.args[0] for call in self.status.call_args_list)


def metadata(video_id: str) -> dict[str, Any]:
    return {
        "id": video_id,
        "title": "Sample",
        "duration": 10,
        "webpage_url": "https://www.youtube.com/watch?v=" + video_id,
        "formats": [
            {"format_id": "137", "vcodec": "avc1", "acodec": "none", "height": 1080},
            {"format_id": "251", "vcodec": "none", "acodec": "opus", "language": "es"},
        ],
    }


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch) -> Job:
    return Job(monkeypatch)


def test_temporary_block_is_retried_once_after_the_configured_wait(
    job: Job, tmp_path: Path
) -> None:
    job.errors[LINKS[0]] = [BOT]
    prefs = replace(PREFS, retry_wait_seconds=120)
    report = job.engine.download(LINKS[0], tmp_path, False, prefs)
    assert report["state"] == "completed" and report["downloaded"]
    assert job.waits == [120]
    assert job.inspected == [LINKS[0]] * 2
    assert "Trying again in 120 seconds" in job.messages()


def test_persistent_block_stops_the_queue(job: Job, tmp_path: Path) -> None:
    job.errors[LINKS[1]] = [BOT, BOT]
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert job.inspected == [LINKS[0], LINKS[1], LINKS[1]]
    assert job.waits == [VIDEO_PAUSE.default, RETRY_WAIT.default]
    assert report["state"] == "stopped"
    assert len(report["downloaded"]) == len(report["failed"]) == 1
    assert report["not_processed"] == [LINKS[2]]
    assert [item["status"] for item in report["items"]] == [
        "downloaded",
        "failed",
        "not_processed",
    ]
    assert "cookies" not in json.dumps(report)
    assert json.loads(Path(report["report_path"]).read_text(encoding="utf-8")) == report

    # Repeating the list goes straight to the pending videos.
    job.inspected.clear()
    job.waits.clear()
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert job.inspected == LINKS[1:]
    assert job.waits == [VIDEO_PAUSE.default]
    assert len(report["archived"]) == 1 and len(report["downloaded"]) == 2


def test_each_video_has_its_own_retry(job: Job, tmp_path: Path) -> None:
    job.errors = {link: [BOT] for link in LINKS}
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert report["state"] == "completed" and len(report["downloaded"]) == 3
    assert job.waits.count(RETRY_WAIT.default) == 3


def test_blocked_individual_video_completes_with_errors(job: Job, tmp_path: Path) -> None:
    job.errors[LINKS[0]] = [BOT, BOT]
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["state"] == "completed_with_errors"
    assert report["failed"] and not report["not_processed"]
    assert "Try again later" in report["error"]


def test_blocked_playlist_fails_the_session(job: Job, tmp_path: Path) -> None:
    url = "https://www.youtube.com/playlist?list=PL_test"
    job.errors[url] = [TOO_MANY, TOO_MANY]
    with pytest.raises(YouTubeBlocked):
        job.engine.download(url, tmp_path, True, PREFS)
    assert job.engine.report and job.engine.report["state"] == "failed"
    assert not job.engine.report["items"]
    assert job.waits == [RETRY_WAIT.default]


def test_limit_while_downloading_repeats_only_the_media(job: Job, tmp_path: Path) -> None:
    job.media_errors = [TOO_MANY]
    report = job.engine.download(LINKS[0], tmp_path, False, PREFS)
    assert report["downloaded"], report["failed"]
    assert job.media == 2 and len(job.inspected) == 1
    assert job.waits == [RETRY_WAIT.default]


def test_persistent_limit_while_downloading_stops_the_queue(job: Job, tmp_path: Path) -> None:
    job.media_errors = [TOO_MANY, TOO_MANY]
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert report["state"] == "stopped" and report["not_processed"] == LINKS[1:]


def test_limit_of_a_stream_in_fragments_is_recognized(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    error = "ERROR: fragment 1 not found, unable to continue"

    def run(command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        on_line("[download] Got error: HTTP Error 429: Too Many Requests. Retrying fragment 1")
        on_line(error)
        raise RuntimeError("yt-dlp failed: " + error)

    monkeypatch.setattr(job.engine.runner, "run", run)
    with pytest.raises(YouTubeBlocked):
        job.engine._run(["-f", "v+a"], workdir=tmp_path)


def test_other_failures_do_not_stop_the_queue(job: Job, tmp_path: Path) -> None:
    job.errors[LINKS[0]] = ["yt-dlp failed: ERROR: [youtube] x: Private video"]
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert report["state"] == "completed_with_errors"
    assert len(report["downloaded"]) == 2 and not report["not_processed"]
    # A failed video also needed requests, so there is a pause after it.
    assert job.waits == [VIDEO_PAUSE.default] * 2


def test_pause_can_be_disabled(job: Job, tmp_path: Path) -> None:
    prefs = replace(PREFS, video_pause_seconds=0)
    assert len(job.engine.download(LINKS, tmp_path, False, prefs)["downloaded"]) == 3
    assert not job.waits


def test_archived_entries_of_a_queue_need_no_requests(job: Job, tmp_path: Path) -> None:
    for video_id in IDS:
        archive_video(tmp_path, video_id)
    report = job.engine.download(LINKS, tmp_path, False, PREFS)
    assert len(report["archived"]) == 3
    assert not job.inspected and not job.waits
    playlist = job.engine.download(
        "https://www.youtube.com/playlist?list=PL_test", tmp_path, True, PREFS
    )
    assert playlist["archived"] == list(IDS)
    assert len(job.inspected) == 1


def test_only_the_archived_fragment_is_skipped(job: Job, tmp_path: Path) -> None:
    archive_clip(tmp_path, IDS[0], TimeRange(1, 4))
    requests = [DownloadRequest(LINKS[0], TimeRange(1, 4)), DownloadRequest(LINKS[0])]
    report = job.engine.download(requests, tmp_path, False, PREFS)
    assert len(report["archived"]) == len(report["downloaded"]) == 1
    assert report["items"][0]["time_range"] == {"start": 1, "end": 4}
    assert not job.waits


@pytest.mark.parametrize("blocked", [True, False])
def test_waits_can_be_cancelled(job: Job, tmp_path: Path, blocked: bool) -> None:
    job.cancel_in_wait = True
    if blocked:
        job.errors[LINKS[0]] = [BOT]
    with pytest.raises(Cancelled):
        job.engine.download(LINKS, tmp_path, False, PREFS)
    report = job.engine.report
    assert report and report["state"] == "cancelled"
    assert len(report["downloaded"]) == (0 if blocked else 1)
    assert len(job.inspected) == 1


@pytest.mark.parametrize("field", ["retry_wait_seconds", "video_pause_seconds"])
def test_invalid_waits_are_rejected(field: str) -> None:
    values: dict[str, Any] = {field: -1}
    with pytest.raises(ValueError, match="Invalid"):
        Preferences(**values).validate()
