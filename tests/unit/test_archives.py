"""Archive of videos: whole videos, fragments and the files of earlier versions."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import Preferences
from youtube_smart_downloader.engine import DownloadEngine
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import archive_video, is_video_archived

WHOLE = "aaaaaaaaaaa"
CLIPPED = "bbbbbbbbbbb"
NEW = "ccccccccccc"
CLIP = TimeRange(1, 4)
VIDEOS = ".ytsd-video.txt"
OLD_WHOLE = ".ytsd-archive.txt"
OLD_CLIPS = ".ytsd-clips.txt"
OLD = {OLD_WHOLE: f"youtube {WHOLE}\n", OLD_CLIPS: f"youtube {CLIPPED} 1-4\n"}
JOINED = [f"youtube {WHOLE}", f"youtube {CLIPPED} 1-4", f"youtube {NEW}"]


def write_old(folder: Path, *names: str) -> None:
    for name in names or OLD:
        (folder / name).write_text(OLD[name], encoding="utf-8")


def archives(folder: Path) -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in folder.glob(".ytsd-*.txt")}


def fail_for(
    monkeypatch: pytest.MonkeyPatch, method: str, condition: Callable[[Path], bool]
) -> None:
    """Make a method of Path fail only for the files that meet the condition."""
    original = getattr(Path, method)

    def run(path: Path, *args: Any, **kwargs: Any) -> Any:
        if condition(path):
            raise PermissionError(13, "Permission denied", str(path))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, method, run)


def test_whole_video_and_fragments_share_the_file_without_blocking(tmp_path: Path) -> None:
    ranges = (TimeRange(1, 4), None, TimeRange(4))
    for index, time_range in enumerate(ranges):
        assert not is_video_archived(tmp_path, NEW, time_range)
        assert archive_video(tmp_path, NEW, time_range) == {}
        assert [is_video_archived(tmp_path, NEW, x) for x in ranges] == [
            position <= index for position in range(len(ranges))
        ]
    assert archives(tmp_path) == {
        VIDEOS: f"youtube {NEW}\nyoutube {NEW} 1-4\nyoutube {NEW} 4-inf\n"
    }


@pytest.mark.parametrize("names", [(OLD_WHOLE,), (OLD_CLIPS,), (OLD_WHOLE, OLD_CLIPS)])
def test_old_files_are_recognized_and_joined(tmp_path: Path, names: tuple[str, ...]) -> None:
    write_old(tmp_path, *names)
    assert is_video_archived(tmp_path, WHOLE, None) == (OLD_WHOLE in names)
    assert is_video_archived(tmp_path, CLIPPED, CLIP) == (OLD_CLIPS in names)
    assert not is_video_archived(tmp_path, WHOLE, CLIP)
    assert not is_video_archived(tmp_path, CLIPPED, None)
    # Reading changes nothing.
    assert set(archives(tmp_path)) == set(names)
    archive_video(tmp_path, NEW)
    expected = "".join(OLD[name] for name in names) + f"youtube {NEW}\n"
    assert archives(tmp_path) == {VIDEOS: expected}


@pytest.mark.parametrize("stop_at", [OLD_WHOLE, OLD_CLIPS])
def test_interrupted_joining_loses_nothing_and_is_finished_later(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stop_at: str
) -> None:
    write_old(tmp_path)
    unlink = Path.unlink

    def stop(path: Path, missing_ok: bool = False) -> None:
        if path.name == stop_at:
            # Not an error that the application handles, such as closing the process.
            raise KeyboardInterrupt
        unlink(path, missing_ok=missing_ok)

    with monkeypatch.context() as interrupted:
        interrupted.setattr(Path, "unlink", stop)
        with pytest.raises(KeyboardInterrupt):
            archive_video(tmp_path, NEW)
    assert archives(tmp_path)[VIDEOS].splitlines() == JOINED
    assert (tmp_path / stop_at).exists()
    archive_video(tmp_path, NEW, CLIP)
    assert archives(tmp_path) == {VIDEOS: "\n".join([*JOINED, f"youtube {NEW} 1-4"]) + "\n"}


def test_failed_write_changes_no_archive(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    write_old(tmp_path)
    (tmp_path / VIDEOS).write_text("youtube ddddddddddd\n", encoding="utf-8")
    before = archives(tmp_path)
    fail_for(monkeypatch, "replace", lambda path: path.name.startswith(VIDEOS))
    with pytest.raises(PermissionError):
        archive_video(tmp_path, NEW)
    assert archives(tmp_path) == before
    assert {path.name for path in tmp_path.iterdir()} == set(before)


def test_old_file_that_cannot_be_read_is_not_deleted(tmp_path: Path) -> None:
    write_old(tmp_path, OLD_WHOLE)
    damaged = b"youtube \xff\n"
    (tmp_path / OLD_CLIPS).write_bytes(damaged)
    with pytest.raises(UnicodeDecodeError):
        archive_video(tmp_path, NEW)
    assert (tmp_path / OLD_CLIPS).read_bytes() == damaged
    assert (tmp_path / OLD_WHOLE).exists() and not (tmp_path / VIDEOS).exists()


# Downloads


class Job:
    """An engine that publishes simulated videos."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.status = Mock()
        self.engine = DownloadEngine(self.status, Mock())
        self.metadata = Mock(
            side_effect=lambda url: {
                "id": url[-11:],
                "title": "Sample",
                "duration": 10,
                "formats": [
                    {"format_id": "a", "vcodec": "none", "acodec": "mp4a.40.2", "language": "es"},
                    {"format_id": "v", "vcodec": "avc1", "acodec": "none", "height": 1080},
                ],
            }
        )
        monkeypatch.setattr(self.engine, "missing_tools", lambda: [])
        monkeypatch.setattr(self.engine, "_metadata", self.metadata)
        monkeypatch.setattr(self.engine, "_run", self.run)
        monkeypatch.setattr(self.engine, "_verify_media", Mock())

    def run(self, arguments: list[str], **_kwargs: Any) -> str:
        folder = Path(arguments[arguments.index("-P") + 1])
        # The name of the work folder starts with the identifier of the video.
        (folder / f"{folder.name[:11]}.mp4").write_bytes(b"fixture")
        return ""

    def download(self, folder: Path, *requests: DownloadRequest) -> Any:
        prefs = Preferences(
            language="es", container="mp4", playlist_subfolder=False, video_pause_seconds=0
        )
        return self.engine.download(list(requests), folder, False, prefs)

    def messages(self) -> str:
        return "\n".join(str(call.args[0]) for call in self.status.call_args_list)


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch) -> Job:
    return Job(monkeypatch)


def link(video_id: str, time_range: TimeRange | None = None) -> DownloadRequest:
    return DownloadRequest(f"https://www.youtube.com/watch?v={video_id}", time_range)


def test_session_with_the_files_of_an_earlier_version(job: Job, tmp_path: Path) -> None:
    write_old(tmp_path)
    recorded = (link(WHOLE), link(CLIPPED, CLIP))
    report = job.download(tmp_path, *recorded)
    assert len(report["archived"]) == 2 and not job.metadata.called
    assert archives(tmp_path) == OLD, "Nothing new was recorded"
    assert job.download(tmp_path, link(NEW))["downloaded"]
    assert archives(tmp_path) == {VIDEOS: "\n".join(JOINED) + "\n"}
    job.metadata.reset_mock()
    assert len(job.download(tmp_path, *recorded, link(NEW))["archived"]) == 3
    assert not job.metadata.called


def test_old_file_that_cannot_be_deleted_is_a_warning(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write_old(tmp_path)
    fail_for(monkeypatch, "unlink", lambda path: path.name == OLD_CLIPS)
    report = job.download(tmp_path, link(NEW))
    assert report["downloaded"] and not report["failed"]
    assert f"could not delete {OLD_CLIPS}" in job.messages()
    assert OLD_WHOLE not in job.messages() and str(tmp_path) not in job.messages()
    assert set(archives(tmp_path)) == {VIDEOS, OLD_CLIPS}
    assert job.download(tmp_path, link(CLIPPED, CLIP))["archived"]


def test_archive_that_cannot_be_written_is_a_warning(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write_old(tmp_path)
    fail_for(monkeypatch, "replace", lambda path: path.name.startswith(VIDEOS))
    report = job.download(tmp_path, link(NEW))
    assert report["downloaded"] and report["state"] == "completed"
    assert "could not record the video as downloaded: Permission denied" in job.messages()
    assert str(tmp_path) not in job.messages()
    assert archives(tmp_path) == OLD
    assert not list(tmp_path.glob(".ytsd-work/*"))


def test_old_file_that_cannot_be_read_is_an_error(job: Job, tmp_path: Path) -> None:
    (tmp_path / OLD_WHOLE).write_bytes(b"youtube \xff\n")
    report = job.download(tmp_path, link(NEW))
    assert report["failed"] and not job.metadata.called
    assert (tmp_path / OLD_WHOLE).exists()
