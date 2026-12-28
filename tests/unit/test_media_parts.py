"""Recognition of lost parts and the handling of failed ranges, without real downloads."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.limits import YouTubeBlocked
from youtube_smart_downloader.media_parts import PartLost, PartMonitor

VIDEO_ID = "abcdefghijk"
IN_PARTS = '[debug] Invoking hlsnative downloader on "https://media.example/v?sig=secret"'
TOTAL = "[hlsnative] Total fragments: 60"
DIRECT = '[debug] Invoking http downloader on "https://media.example/a?sig=secret"'
GIVEN_UP = "[download] Got error: HTTP Error 404: Not Found. Giving up after 10 retries"
SKIPPED = "[hls @ 0x55e28f8ba980] Segment 30 of playlist 0 failed too many times, skipping"
LIMITED = "[https @ 0x7f3d08001180] HTTP error 429 Too Many Requests"


@pytest.mark.parametrize(
    "line",
    [
        SKIPPED,
        "[dash @ 000001f2a0b0c0d0] Failed to open fragment of playlist",
        "[https @ 0x7f6dfc001180] Stream ends prematurely at 81466, should be 244400",
        f"frame=  24 fps=0.0 q=-1.0 size=0kB {SKIPPED}",
    ],
)
def test_a_part_that_ffmpeg_skips_is_lost(line: str) -> None:
    with pytest.raises(PartLost, match="^A part of the media could not be downloaded"):
        PartMonitor().add(line)


@pytest.mark.parametrize(
    "line",
    [
        "[http @ 0x55639eedcf40] HTTP error 404 Not Found",
        "[in#1/mov,mp4 @ 0x55e28f8cc700] Error during demuxing: Invalid data found",
        "    title           : Stream ends prematurely at 1, should be 2",
        "[download] Got error: HTTP Error 404: Not Found. Retrying fragment 31 (10/10)...",
        "[hls @ 0x55e28f8ba980] Opening 'https://media.example/skipping' for reading",
    ],
)
def test_other_lines_do_not_lose_a_part(line: str) -> None:
    monitor = PartMonitor()
    for text in (IN_PARTS, TOTAL, line):
        monitor.add(text)
    assert monitor.lost is None


@pytest.mark.parametrize(
    ("line", "cause"),
    [
        (GIVEN_UP, "HTTP error 404"),
        (
            "[download] Got error: HTTPSConnectionPool(host='media.example', port=443): Max "
            "retries exceeded with url: /videoplayback?sig=secret. Giving up after 10 retries",
            "its data did not arrive completely",
        ),
        ("ERROR: Did not get any data blocks", "its data did not arrive completely"),
        ("ERROR: fragment 3 not found, unable to continue", "its data did not arrive completely"),
    ],
)
def test_a_part_that_yt_dlp_cannot_get_is_lost_without_private_data(line: str, cause: str) -> None:
    monitor = PartMonitor()
    for text in (IN_PARTS, TOTAL, line):
        monitor.add(text)
    assert monitor.lost
    assert f"({cause})" in str(monitor.lost)
    assert "secret" not in str(monitor.lost) and "media.example" not in str(monitor.lost)


def test_a_failure_of_a_single_file_is_not_of_a_part() -> None:
    monitor = PartMonitor()
    for text in (IN_PARTS, TOTAL, DIRECT, GIVEN_UP):
        monitor.add(text)
    assert monitor.lost is None


class RangeJob:
    """An engine whose FFmpeg finishes a file before the application reads the given line."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, workdir: Path, lines: list[str]) -> None:
        self.workdir = workdir
        self.lines = lines
        self.media = workdir / f"{VIDEO_ID}.mkv"
        self.found: list[bool] = []
        self.engine = DownloadEngine(Mock(), Mock())
        monkeypatch.setattr(self.engine, "_wait", Mock())
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def run(self, _command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        self.found.append(self.media.exists())
        self.media.write_bytes(b"media")
        if self.lines:
            line = self.lines.pop(0)
            if line == "cancel":
                raise Cancelled()
            on_line(line)
        return ""

    def download(self) -> None:
        self.engine._run_range(
            lambda: self.engine._run([], workdir=self.workdir), self.workdir, VIDEO_ID
        )


@pytest.mark.parametrize(
    ("line", "error"), [(SKIPPED, PartLost), (LIMITED, None), ("cancel", Cancelled)]
)
def test_media_of_a_failed_range_is_never_reused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, line: str, error: type[Exception] | None
) -> None:
    (tmp_path / "source.info.json").write_text("{}", encoding="utf-8")
    job = RangeJob(monkeypatch, tmp_path, [line])
    if error:
        with pytest.raises(error):
            job.download()
        assert [path.name for path in tmp_path.glob(f"{VIDEO_ID}.*")] == []
        job.download()
    else:
        job.download()  # The limit is retried in the same call.
    assert job.found == [False, False]
    assert job.media.exists() and (tmp_path / "source.info.json").exists()


def test_a_persistent_limit_of_a_range_leaves_no_media(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job = RangeJob(monkeypatch, tmp_path, [LIMITED, LIMITED])
    with pytest.raises(YouTubeBlocked):
        job.download()
    assert not job.media.exists()


def test_media_that_cannot_be_deleted_is_not_reused_later(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job = RangeJob(monkeypatch, tmp_path, [SKIPPED])
    with monkeypatch.context() as locked:
        locked.setattr(Path, "unlink", Mock(side_effect=PermissionError(str(tmp_path))))
        with pytest.raises(PartLost):
            job.download()
        with pytest.raises(RuntimeError, match="Could not delete the incomplete media") as error:
            job.download()
        assert str(tmp_path) not in str(error.value)
    assert job.media.exists() and job.found == [False]
    job.download()
    assert job.found == [False, False]


def test_the_finished_media_of_a_range_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job = RangeJob(monkeypatch, tmp_path, [])
    job.download()
    job.download()
    assert job.found == [False, True]
