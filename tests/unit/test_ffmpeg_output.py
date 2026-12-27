from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import pytest

from youtube_smart_downloader.ffmpeg_output import ErrorCollector, clean

WINDOWS: Any = PureWindowsPath(r"C:\Users\Some User\Videos\.ytsd-work\id")
LINUX: Any = PurePosixPath("/home/some user/videos/.ytsd-work/id")


@pytest.mark.parametrize(
    "workdir,text,expected",
    [
        (
            WINDOWS,
            r"Error opening file:C:\Users\Some User\Videos\.ytsd-work\id\a.mkv: No space left",
            "Error opening a.mkv: No space left",
        ),
        (
            WINDOWS,
            "Error opening c:/users/some user/videos/.ytsd-work/id/a.mkv: No space left",
            "Error opening a.mkv: No space left",
        ),
        (WINDOWS, r"Error opening C:\Users\Some User\b.mkv: Denied", "Error opening <path>"),
        (WINDOWS, r"Error opening \\server\share\b.mkv: Denied", "Error opening <path>"),
        (LINUX, "Error in '/home/some user/b.mkv': Denied", "Error in '<path>"),
        (LINUX, "Error in /home/some user/videos/.ytsd-work/id/a.mkv", "Error in a.mkv"),
        (LINUX, "Failed https://media.example/v?sig=secret now", "Failed <URL> now"),
        (LINUX, "Invalid audio/video ratio 4/3", "Invalid audio/video ratio 4/3"),
        (WINDOWS, "[mov @ 000001f2a0b0c0d0] [error] Bad packet", "Bad packet"),
    ],
)
def test_clean_removes_private_data(workdir: Path, text: str, expected: str) -> None:
    assert clean(text, workdir) == expected


def test_only_the_first_errors_of_the_last_run_are_kept() -> None:
    errors = ErrorCollector(LINUX)
    errors.add("[error] From a previous run")
    errors.add("[debug] ffmpeg command line: ffmpeg -i a.mp4")
    for line in (
        "[matroska @ 0x1] [warning] Not an error",
        "[matroska @ 0x1] [error] One.",
        "[aac @ 0x2] [error] One",
        "[fatal] Two",
        "[fatal] Conversion failed!",
        "[error] Three",
        "[error] Four",
    ):
        errors.add(line)
    assert errors.reasons == ["One", "Two", "Three"]


def test_error_without_recognized_reason_is_kept() -> None:
    errors = ErrorCollector(LINUX)
    errors.add("Conversion failed!")
    assert (
        errors.explain("ffmpeg failed: Conversion failed!") == "ffmpeg failed: Conversion failed!"
    )
