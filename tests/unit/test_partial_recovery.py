"""Recovery of the partial files that the server rejects with HTTP 416, without real downloads."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.engine import Cancelled, DownloadEngine, _partial_file
from youtube_smart_downloader.limits import RETRY_WAIT, YouTubeBlocked

VIDEO_ID = "abcdefghijk"
REJECTED = "ERROR: unable to download video data: HTTP Error 416: Requested Range Not Satisfiable"
PART_REJECTED = (
    "[download] Got error: HTTP Error 416: Requested Range Not Satisfiable. "
    "Retrying fragment 2 (1/10)..."
)
LIMITED = "ERROR: unable to download video data: HTTP Error 429: Too Many Requests"
CONTENT = b"0123456789"


class Job:
    """An engine whose yt-dlp ends with the given lines, one for each run, or successfully."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, workdir: Path, lines: list[str]) -> None:
        self.workdir = workdir
        self.lines = lines
        self.before_run: Callable[[], None] = lambda: None
        self.sizes: list[dict[str, int]] = []
        self.waits: list[float] = []
        self.engine = DownloadEngine(Mock(), Mock())
        monkeypatch.setattr(self.engine.cancel_event, "wait", self.wait)
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def wait(self, seconds: float) -> bool:
        self.waits.append(seconds)
        return False

    def run(self, _command: list[str], *, on_line: Callable[[str], None], **_kwargs: Any) -> str:
        self.engine.runner.check_cancelled()
        self.sizes.append({path.name: path.stat().st_size for path in self.workdir.iterdir()})
        self.before_run()
        if not self.lines:
            return ""
        line = self.lines.pop(0)
        on_line(line)
        raise RuntimeError(f"yt-dlp failed: {line}")

    def download(self) -> None:
        self.engine._run_resuming(
            lambda tracks: self.engine._run([], workdir=self.workdir, tracks=tracks),
            self.workdir,
            VIDEO_ID,
        )


def write(folder: Path, *names: str) -> None:
    for name in names:
        (folder / f"{VIDEO_ID}.{name}").write_bytes(CONTENT)


def test_only_the_partial_file_of_the_request_is_chosen(tmp_path: Path) -> None:
    write(tmp_path, "f1.mp4", "mkv", "final.mkv")
    (tmp_path / "subtitle-0.es.vtt.part").write_bytes(CONTENT)
    assert _partial_file(tmp_path, VIDEO_ID, None) is None
    # A finished track in parts left the file of a part that yt-dlp skipped.
    write(tmp_path, "f1.mp4.part-Frag2.part", "f2.m4a.part")
    assert _partial_file(tmp_path, VIDEO_ID, None) == tmp_path / f"{VIDEO_ID}.f2.m4a.part"
    assert _partial_file(tmp_path, VIDEO_ID, 2) is None


def test_the_parts_already_joined_are_never_chosen(tmp_path: Path) -> None:
    write(tmp_path, "f1.mp4.part", "f1.mp4.ytdl")
    assert _partial_file(tmp_path, VIDEO_ID, None) is None
    assert _partial_file(tmp_path, VIDEO_ID, 2) is None
    write(tmp_path, "f1.mp4.part-Frag2.part", "f1.mp4.part-Frag12.part")
    assert _partial_file(tmp_path, VIDEO_ID, None) is None
    assert _partial_file(tmp_path, VIDEO_ID, 2) == tmp_path / f"{VIDEO_ID}.f1.mp4.part-Frag2.part"


@pytest.mark.parametrize(
    ("line", "partial", "others"),
    [
        (REJECTED, "f2.m4a.part", ("f1.mp4",)),
        (PART_REJECTED, "f1.mp4.part-Frag2.part", ("f1.mp4.part", "f1.mp4.ytdl")),
    ],
)
def test_a_file_is_shortened_once_and_discarded_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    line: str,
    partial: str,
    others: tuple[str, ...],
) -> None:
    write(tmp_path, partial, *others)
    job = Job(monkeypatch, tmp_path, [line] * 10)
    # yt-dlp creates the partial file again after it was discarded.
    job.before_run = lambda: write(tmp_path, partial) if len(job.sizes) == 3 else None
    with pytest.raises(RuntimeError, match="^yt-dlp failed: .*HTTP Error 416: Requested Range Not"):
        job.download()
    size = len(CONTENT)
    kept = {f"{VIDEO_ID}.{name}": size for name in others}
    name = f"{VIDEO_ID}.{partial}"
    assert job.sizes == [{**kept, name: size}, {**kept, name: size - 1}, kept]
    assert not job.waits


@pytest.mark.parametrize("line", [REJECTED, PART_REJECTED])
def test_a_rejection_without_a_partial_file_is_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, line: str
) -> None:
    write(tmp_path, "f1.mp4")
    job = Job(monkeypatch, tmp_path, [line] * 10)
    with pytest.raises(RuntimeError, match="HTTP Error 416") as error:
        job.download()
    assert len(job.sizes) == 1
    assert "Retrying" not in str(error.value)


def test_other_errors_keep_the_partial_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write(tmp_path, "f1.mp4.part")
    job = Job(monkeypatch, tmp_path, [REJECTED.replace("416", "403")])
    with pytest.raises(RuntimeError, match="HTTP Error 403"):
        job.download()
    assert len(job.sizes) == 1
    assert (tmp_path / f"{VIDEO_ID}.f1.mp4.part").read_bytes() == CONTENT


def test_a_limit_during_the_recovery_waits_and_continues_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write(tmp_path, "f1.mp4.part")
    job = Job(monkeypatch, tmp_path, [REJECTED, LIMITED, REJECTED])
    job.download()
    assert job.waits == [RETRY_WAIT.default]
    size = len(CONTENT)
    assert [list(sizes.values()) for sizes in job.sizes] == [[size], [size - 1], [size - 1], []]


def test_a_persistent_limit_during_the_recovery_is_a_block(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write(tmp_path, "f1.mp4.part")
    job = Job(monkeypatch, tmp_path, [REJECTED, LIMITED, LIMITED])
    with pytest.raises(YouTubeBlocked):
        job.download()
    assert job.waits == [RETRY_WAIT.default]


def test_the_recovery_can_be_cancelled(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    write(tmp_path, "f1.mp4.part")
    job = Job(monkeypatch, tmp_path, [REJECTED] * 10)
    job.before_run = job.engine.cancel
    with pytest.raises(Cancelled):
        job.download()
    assert len(job.sizes) == 1


def test_a_file_that_cannot_be_changed_reports_the_original_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write(tmp_path, "f1.mp4.part")
    job = Job(monkeypatch, tmp_path, [REJECTED] * 10)
    monkeypatch.setattr("os.truncate", Mock(side_effect=PermissionError(str(tmp_path))))
    with pytest.raises(RuntimeError, match="HTTP Error 416") as error:
        job.download()
    assert str(tmp_path) not in str(error.value)
