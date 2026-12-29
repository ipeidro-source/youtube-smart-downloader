"""Which media of an attempt that did not end well is reused, without real downloads."""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import AUDIO, Preferences
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.limits import YouTubeBlocked
from youtube_smart_downloader.media_parts import PartLost, TrackMonitor
from youtube_smart_downloader.requests import DownloadRequest, TimeRange

VIDEO_ID = "abcdefghijk"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"
INVOKING = '[debug] Invoking http downloader on "https://media.example/v?sig=secret"'
MERGER = f'[Merger] Merging formats into "/work/{VIDEO_ID}.mkv"'
SKIPPED = "[hls @ 0x55e28f8ba980] Segment 30 of playlist 0 failed too many times, skipping"
LIMITED = "[https @ 0x7f3d08001180] HTTP error 429 Too Many Requests"
CANCEL = "cancel"


def destination(name: str, folder: str = "/work/") -> str:
    return f"[download] Destination: {folder}{VIDEO_ID}.{name}"


@pytest.mark.parametrize(
    ("lines", "confirmed"),
    [
        ([INVOKING, destination("f1.mp4")], set()),
        ([destination("f1.mp4"), destination("f2.m4a")], {"f1.mp4"}),
        ([destination("f1.mp4", "C:\\some work\\"), MERGER], {"f1.mp4"}),
        # The next track can fail before it has a destination.
        ([INVOKING, destination("f1.mp4"), INVOKING], {"f1.mp4"}),
        ([destination("f1.mp4"), INVOKING, destination("f2.m4a"), MERGER], {"f1.mp4", "f2.m4a"}),
        # The same track is announced again after a failed connection.
        ([destination("f1.mp4"), destination("f1.mp4")], set()),
        ([destination("f1.mp4"), "[download] 100% of 1MiB", SKIPPED], set()),
        ([destination("f1.mp4"), f"    title : {MERGER}", f"  {destination('f2.m4a')}"], set()),
        ([MERGER], set()),
    ],
)
def test_a_track_is_confirmed_by_the_next_step(lines: list[str], confirmed: set[str]) -> None:
    tracks = TrackMonitor()
    for line in lines:
        tracks.add(line)
    assert tracks.confirmed == {f"{VIDEO_ID}.{name}" for name in confirmed}


class Job:
    """An engine whose yt-dlp writes files before the application reads the given lines."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        workdir: Path,
        written: list[str],
        *runs: list[str],
    ) -> None:
        self.workdir = workdir
        self.written = written
        self.runs = list(runs)
        self.found: list[set[str]] = []
        self.engine = DownloadEngine(Mock(), Mock())
        monkeypatch.setattr(self.engine, "_wait", Mock())
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def files(self) -> set[str]:
        return {path.name.removeprefix(f"{VIDEO_ID}.") for path in self.workdir.iterdir()}

    def run(self, _command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        self.found.append(self.files())
        for name in self.written:
            (self.workdir / f"{VIDEO_ID}.{name}").write_bytes(b"media")
        for line in self.runs.pop(0) if self.runs else []:
            if line == CANCEL:
                raise Cancelled()
            on_line(line)
            if line.startswith("ERROR:"):
                raise RuntimeError(f"yt-dlp failed: {line}")
        return ""

    def download(self) -> None:
        self.engine._run_resuming(
            lambda tracks: self.engine._run([], workdir=self.workdir, tracks=tracks),
            self.workdir,
            VIDEO_ID,
        )


@pytest.mark.parametrize(
    ("last", "error"),
    [(SKIPPED, PartLost), (CANCEL, Cancelled), ("ERROR: unknown", RuntimeError)],
)
def test_only_tracks_without_doubt_are_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, last: str, error: type[Exception]
) -> None:
    # The first two tracks and the partial files are of the earlier attempt.
    earlier = {"f0.mp4", "f5.m4a.part", "source.info.json", "subtitle-0.ready.srt"}
    for name in earlier:
        prefix = "" if name.startswith(("source", "subtitle")) else f"{VIDEO_ID}."
        (tmp_path / f"{prefix}{name}").write_bytes(b"earlier")
    partial = ["f4.m4a.part", "f4.m4a.ytdl", "f4.m4a.part-Frag2", "f4.m4a.part-Frag3.part"]
    # yt-dlp finished more files than the application read.
    written = ["f1.m4a", "f2.m4a", "f3.m4a", *partial, "temp.mkv", "mkv"]
    job = Job(
        monkeypatch,
        tmp_path,
        written,
        [INVOKING, destination("f1.m4a"), INVOKING, destination("f2.m4a"), last],
    )
    with pytest.raises(error):
        job.download()
    assert job.files() == earlier | {"f1.m4a", *partial}


def test_a_limit_does_not_reuse_a_doubtful_track_in_the_same_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    job = Job(monkeypatch, tmp_path, ["f1.mp4", "mkv"], [destination("f1.mp4"), LIMITED])
    job.download()
    assert job.found == [set(), set()]
    assert job.files() == {"f1.mp4", "mkv"}, "The media of a download that ends well is kept"


def test_a_persistent_limit_leaves_no_doubtful_track(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    limited = [destination("f1.mp4"), LIMITED]
    job = Job(monkeypatch, tmp_path, ["f1.mp4"], limited, limited)
    with pytest.raises(YouTubeBlocked):
        job.download()
    assert not job.files()


def lock(patch: pytest.MonkeyPatch, *names: str) -> None:
    """Make some media impossible to delete, as if another program was using it."""
    unlink = Path.unlink

    def locked(path: Path, missing_ok: bool = False) -> None:
        if path.name in {f"{VIDEO_ID}.{name}" for name in names}:
            raise PermissionError(str(path))
        unlink(path, missing_ok=missing_ok)

    patch.setattr(Path, "unlink", locked)


def test_a_doubtful_track_that_cannot_be_deleted_is_not_reused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    lines = [destination("f1.mp4"), destination("f2.m4a"), SKIPPED]
    job = Job(monkeypatch, tmp_path, ["f1.mp4", "f2.m4a", "mkv"], lines)
    with monkeypatch.context() as patch:
        lock(patch, "f2.m4a")
        with pytest.raises(PartLost):
            job.download()
        assert "mkv" not in job.files(), "The other files are deleted"
        for _attempt in range(2):
            with pytest.raises(RuntimeError, match="Close the programs that use it") as error:
                job.download()
            assert str(tmp_path) not in str(error.value)
    assert len(job.found) == 1
    job.download()
    assert job.found == [set(), set()], "All the media is deleted before downloading"
    job.download()
    assert job.found[2] == {"f1.mp4", "f2.m4a", "mkv"}


METADATA: dict[str, Any] = {
    "id": VIDEO_ID,
    "title": "Sample",
    "duration": 10,
    "subtitles": {"es": [{"ext": "vtt", "url": "https://media.example/es.vtt"}]},
    "formats": [
        {"format_id": "v", "vcodec": "avc1", "acodec": "none", "height": 1080, "ext": "mp4"},
        {
            "format_id": "es",
            "vcodec": "none",
            "acodec": "mp4a.40.2",
            "language": "es",
            "ext": "m4a",
        },
    ],
}
VIDEO_FILES = ("fv.mp4", "fes.m4a", "mkv")
AUDIO_FILES = ("m4a",)


class FinishedJob:
    """An engine that acquires and assembles the media, and then validates it as told."""

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, folder: Path, content: str, time_range: Any
    ) -> None:
        self.folder = folder
        self.source = DownloadRequest(URL, time_range)
        self.names = AUDIO_FILES if content == AUDIO else VIDEO_FILES
        self.prefs = (
            Preferences(content=AUDIO, audio_languages=("es",), playlist_subfolder=False)
            if content == AUDIO
            else Preferences(
                audio_languages=("es",), subtitle_languages=("es",), playlist_subfolder=False
            )
        )
        self.verify: Callable[[], None] = lambda: None
        self.reused: list[bool] = []
        self.monkeypatch = monkeypatch
        self.start()

    def start(self) -> None:
        """Use a new engine, as every session does."""
        self.engine = DownloadEngine(Mock(), Mock())
        for name, value in {
            "missing_tools": lambda: [],
            "_metadata": lambda *_args, **_kwargs: METADATA,
            "_run": self.acquire,
            "_request_subtitle": self.subtitle,
            "_verify_media": lambda *_args, **_kwargs: self.verify(),
            "_verify_audio": lambda *_args, **_kwargs: self.verify(),
        }.items():
            self.monkeypatch.setattr(self.engine, name, value)
        self.monkeypatch.setattr(self.engine.runner, "run", self.assemble)

    def acquire(self, _arguments: list[str], *, workdir: Path, **_kwargs: Any) -> str:
        media = [workdir / f"{VIDEO_ID}.{name}" for name in self.names]
        self.reused.append(all(path.exists() for path in media))
        for path in media:
            path.write_bytes(b"media")
        return ""

    @staticmethod
    def subtitle(_metadata: Any, _workdir: Path, *args: Any, **_kwargs: Any) -> str:
        args[2].write_text("1\n00:00:00,100 --> 00:00:09,000\nText\n", encoding="utf-8")
        return ""

    def assemble(self, command: list[str], **_kwargs: Any) -> str:
        Path(command[-1]).write_bytes(b"assembled")
        return ""

    def download(self) -> Any:
        return self.engine.download(self.source, self.folder, False, self.prefs)

    def work(self) -> set[str]:
        return {path.name for path in (self.folder / ".ytsd-work").glob("*/*")}


@pytest.fixture(params=[None, TimeRange(1, 5)], ids=["whole", "range"])
def time_range(request: pytest.FixtureRequest) -> Any:
    return request.param


@pytest.fixture(params=["video", AUDIO])
def finished(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    time_range: Any,
) -> FinishedJob:
    return FinishedJob(monkeypatch, tmp_path, request.param, time_range)


def rejected() -> None:
    raise RuntimeError("The final file appears incomplete (shorter than expected)")


def test_a_rejected_result_deletes_its_media_and_keeps_the_subtitles(finished: FinishedJob) -> None:
    finished.verify = rejected
    report = finished.download()
    assert "appears incomplete" in report["failed"][0]
    work = finished.work()
    assert not [name for name in work if name.startswith(f"{VIDEO_ID}.")]
    assert "source.info.json" in work and "range.unfinished" not in work
    assert ("subtitle-0.ready.srt" in work) == (finished.names == VIDEO_FILES)
    finished.start()
    finished.verify = lambda: None
    assert finished.download()["downloaded"]
    assert finished.reused == [False, False]


@pytest.mark.parametrize("error", [Cancelled(), RuntimeError("Could not confirm termination")])
def test_a_cancelled_validation_keeps_the_media(finished: FinishedJob, error: Exception) -> None:
    def cancel() -> None:
        finished.engine.cancel()
        raise error

    finished.verify = cancel
    with pytest.raises(Cancelled):
        finished.download()
    assert {f"{VIDEO_ID}.{name}" for name in finished.names} <= finished.work()
    finished.start()
    # The assembled file is not valid, but only because it was interrupted.
    results: Iterator[Callable[[], None]] = iter([rejected, lambda: None])
    finished.verify = lambda: next(results)()
    assert finished.download()["downloaded"]
    assert finished.reused == [False, True]


def test_rejected_media_that_cannot_be_deleted_is_not_reused(
    finished: FinishedJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    finished.verify = rejected
    with monkeypatch.context() as patch:
        lock(patch, *finished.names)
        assert "appears incomplete" in finished.download()["failed"][0]
        finished.start()
        finished.verify = lambda: None
        assert "Close the programs that use it" in finished.download()["failed"][0]
    assert finished.reused == [False]
    finished.start()
    assert finished.download()["downloaded"]
    assert finished.reused == [False, False]
