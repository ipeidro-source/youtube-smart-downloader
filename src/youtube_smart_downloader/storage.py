"""Atomic local files and structured download reports."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, NotRequired, TypedDict

from .requests import TimeRange

_REPORTS_FOLDER = "download-reports"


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
    else:
        os.link(source, destination)
        source.unlink()


def read_archive(directory: Path) -> set[str]:
    """Return the whole videos already downloaded to the directory."""
    try:
        return set((directory / ".ytsd-archive.txt").read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        return set()


def archive_video(directory: Path, video_id: str) -> None:
    """Record a whole video as downloaded."""
    archive = read_archive(directory)
    archive.add("youtube " + video_id)
    atomic_text(directory / ".ytsd-archive.txt", "\n".join(sorted(archive)) + "\n")


def read_clip_archive(directory: Path) -> set[str]:
    """Return the video parts already downloaded to the directory."""
    try:
        return set((directory / ".ytsd-clips.txt").read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        return set()


def clip_key(video_id: str, time_range: TimeRange) -> str:
    """Return the archive entry of a part of a video."""
    return f"youtube {video_id} {time_range.key}"


def archive_clip(directory: Path, video_id: str, time_range: TimeRange) -> None:
    """Record a part of a video as downloaded."""
    archive = read_clip_archive(directory)
    archive.add(clip_key(video_id, time_range))
    atomic_text(directory / ".ytsd-clips.txt", "\n".join(sorted(archive)) + "\n")


def _read_audio_archive(directory: Path) -> set[str]:
    try:
        return set((directory / ".ytsd-audio.txt").read_text(encoding="utf-8").splitlines())
    except FileNotFoundError:
        return set()


def _audio_key(video_id: str, time_range: TimeRange | None, language: str) -> str:
    identity = clip_key(video_id, time_range) if time_range else "youtube " + video_id
    return f"{identity} {language}"


def archive_audio(
    directory: Path, video_id: str, time_range: TimeRange | None, languages: tuple[str, ...]
) -> None:
    """Record the audio of a video, or of a part of it, for the languages as requested."""
    archive = _read_audio_archive(directory)
    archive.update(_audio_key(video_id, time_range, language) for language in languages)
    atomic_text(directory / ".ytsd-audio.txt", "\n".join(sorted(archive)) + "\n")


def archived_audio(
    directory: Path, video_id: str, time_range: TimeRange | None, languages: tuple[str, ...]
) -> tuple[str, ...]:
    """Return the requested languages whose audio was already obtained in the directory."""
    archive = _read_audio_archive(directory)
    return tuple(x for x in languages if _audio_key(video_id, time_range, x) in archive)


def is_archived(directory: Path, video_id: str, time_range: TimeRange | None) -> bool:
    """Tell whether the video, or that part of it, was already downloaded to the directory."""
    if time_range:
        return clip_key(video_id, time_range) in read_clip_archive(directory)
    return "youtube " + video_id in read_archive(directory)
