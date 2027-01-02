"""Atomic local files and structured download reports."""

from __future__ import annotations

import contextlib
import errno
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, NotRequired, TypedDict

from .core import AUDIO, BEST_AUDIO, COMPATIBLE_AUDIO, SUBTITLES, VIDEO
from .requests import TimeRange

_REPORTS_FOLDER = "download-reports"

# Files of each folder with what was already downloaded to it, whole or in part.
_ARCHIVES = {
    VIDEO: ".ytsd-video.txt",
    AUDIO: ".ytsd-audio.txt",
    SUBTITLES: ".ytsd-subtitles.txt",
}
# Whole videos and fragments, in version 0.4.1 and earlier ones.
_OLD_VIDEO_ARCHIVES = (".ytsd-archive.txt", ".ytsd-clips.txt")

# Errors of a disk without hard links, such as exFAT or FAT, on Linux and macOS.
_NO_HARD_LINKS = frozenset({errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS})


class DownloadReport(TypedDict):
    """Result of a job, as saved in the report of its session."""

    schema_version: int
    impersonation: NotRequired[str]
    content: str
    downloaded: list[str]
    archived: list[str]
    existing: list[str]
    omitted: list[str]
    failed: list[str]
    incomplete: list[str]
    not_processed: list[str]
    items: list[dict[str, Any]]
    directory: str
    state: str
    report_path: str
    error: str


def atomic_text(path: Path, text: str) -> None:
    """Write a text file completely or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def create_report_file(directory: Path, started: datetime) -> Path:
    """Create the empty report of a session, without using the name of any existing file."""
    folder = directory / _REPORTS_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    name = f"download-report {started:%Y-%m-%d %H-%M-%S}"
    path = folder / f"{name}.json"
    number = 1
    while True:
        try:
            path.touch(exist_ok=False)
            return path
        except FileExistsError:
            number += 1
            path = folder / f"{name} ({number}).json"


def write_report(report: DownloadReport) -> None:
    """Replace the report of the session with its current content."""
    text = json.dumps(report, indent=2, ensure_ascii=False)
    atomic_text(Path(report["report_path"]), text)


def publish_file(source: Path, destination: Path) -> None:
    """Publish on the same volume, atomically, without overwriting an existing file."""
    if os.name == "nt":
        source.rename(destination)
        return
    try:
        os.link(source, destination)
    except OSError as exc:
        if exc.errno not in _NO_HARD_LINKS:
            raise
        _publish_without_links(source, destination)
    else:
        source.unlink()


def _publish_without_links(source: Path, destination: Path) -> None:
    """Reserve the name with an empty file, which fails if it exists, and then replace it."""
    destination.touch(exist_ok=False)
    try:
        source.replace(destination)
    except BaseException:
        with contextlib.suppress(OSError):
            destination.unlink()
        raise


def _read_entries(path: Path) -> set[str]:
    try:
        return set(path.read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        return set()


def _write_entries(path: Path, entries: set[str]) -> None:
    atomic_text(path, "\n".join(sorted(entries)) + "\n")


def _identity(video_id: str, time_range: TimeRange | None) -> str:
    """Return the archive entry of a video or of a part of it."""
    return f"youtube {video_id}" + (f" {time_range.key}" if time_range else "")


def _read_video_archive(directory: Path) -> set[str]:
    names = (_ARCHIVES[VIDEO], *_OLD_VIDEO_ARCHIVES)
    return set().union(*(_read_entries(directory / name) for name in names))


def is_video_archived(directory: Path, video_id: str, time_range: TimeRange | None) -> bool:
    """Tell whether the video, or that part of it, was already downloaded to the directory."""
    return _identity(video_id, time_range) in _read_video_archive(directory)


def archive_video(
    directory: Path, video_id: str, time_range: TimeRange | None = None
) -> dict[str, OSError]:
    """Record a video, or a part of it, as downloaded, and join the files of earlier versions.

    Return the old files that could not be deleted. Their entries are still read, so nothing
    depends on deleting them.
    """
    entries = _read_video_archive(directory)
    entries.add(_identity(video_id, time_range))
    # The old files can only be deleted once this one has all their entries.
    _write_entries(directory / _ARCHIVES[VIDEO], entries)
    remaining: dict[str, OSError] = {}
    for name in _OLD_VIDEO_ARCHIVES:
        try:
            (directory / name).unlink(missing_ok=True)
        except OSError as exc:
            remaining[name] = exc
    return remaining


def _language_entry(identity: str, content: str, language: str, audio_quality: str) -> str:
    """Return the archive entry of one requested language.

    An audio entry without quality is a compatible one, as before the user could choose it.
    """
    best = content == AUDIO and audio_quality == BEST_AUDIO
    return f"{identity} {language}" + (f" {BEST_AUDIO}" if best else "")


def archived_languages(
    directory: Path,
    content: str,
    video_id: str,
    time_range: TimeRange | None,
    languages: tuple[str, ...],
    *,
    audio_quality: str = COMPATIBLE_AUDIO,
) -> tuple[str, ...]:
    """Return the requested languages whose audio or subtitles the directory already got.

    The quality only distinguishes the audio.
    """
    entries = _read_entries(directory / _ARCHIVES[content])
    identity = _identity(video_id, time_range)
    return tuple(
        x for x in languages if _language_entry(identity, content, x, audio_quality) in entries
    )


def archive_languages(
    directory: Path,
    content: str,
    video_id: str,
    time_range: TimeRange | None,
    languages: tuple[str, ...],
    *,
    audio_quality: str = COMPATIBLE_AUDIO,
) -> None:
    """Record the audio or the subtitles of a video, or of a part of it, as requested.

    The quality only distinguishes the audio.
    """
    path = directory / _ARCHIVES[content]
    identity = _identity(video_id, time_range)
    entries = {_language_entry(identity, content, x, audio_quality) for x in languages}
    _write_entries(path, _read_entries(path) | entries)
