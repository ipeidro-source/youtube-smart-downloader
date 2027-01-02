"""Download orchestration; processes and atomic persistence live in separate modules."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

from .core import (
    ADVANCED_SETTINGS_LABEL,
    AUDIO,
    AUDIO_QUALITIES,
    COMPATIBLE_AUDIO,
    CONTENT_LABELS,
    FRAGMENT_RETRY_ARGS,
    IMPERSONATION_LABEL,
    NARRATOR_IGNORED,
    PLAYER_CHALLENGE_HINT,
    SUBTITLE_FORMATS,
    SUBTITLES,
    VIDEO,
    AudioChoice,
    AudioFile,
    FileName,
    Preferences,
    TrackPlan,
    accepted_formats,
    audio_args,
    describe_format,
    download_args,
    missing_audio_reason,
    missing_language_reason,
    missing_subtitles_reason,
    player_challenge_failed,
    resolve_audio_files,
    resolve_subtitles,
    resolve_tracks,
    safe_name,
    same_audio_with_any_quality,
    select_audio,
    select_video,
    valid_youtube_url,
)
from .ffmpeg_output import LOG_LEVEL, ErrorCollector, clean
from .inputs import classify_url
from .languages import container_language
from .limits import (
    LIMIT_RETRIES,
    RETRY_WAIT,
    TOO_MANY_REQUESTS,
    YouTubeBlocked,
    block_reason,
    subtitle_failure,
    too_many_requests,
)
from .media_parts import PartLost, PartMonitor, TrackMonitor
from .processes import Cancelled as Cancelled
from .processes import ProcessRunner
from .requests import DownloadRequest, TimeRange
from .storage import (
    DownloadReport,
    archive_languages,
    archive_video,
    archived_languages,
    atomic_text,
    create_report_file,
    is_video_archived,
    publish_file,
    write_report,
)
from .subtitles import clip_subrip, has_text
from .tools import ToolManager, ToolPaths

T = TypeVar("T")

_POSTPROCESSING_ERROR = "ERROR: Postprocessing: "

_RANGE_REJECTED = re.compile(r"\bHTTP Error 416\b[^.]*")
_PART_REJECTED = re.compile(_RANGE_REJECTED.pattern + r"\. Retrying fragment (\d+)")

# File of the work folder that marks its media as not reusable: a range whose download did not
# finish successfully, or media that could not be deleted. Version 0.4.2 used it only for ranges,
# and the name is the same so that its marks are still respected.
_UNUSABLE_MEDIA = "range.unfinished"

# Accepted difference with the expected duration: the greater of both.
_DURATION_TOLERANCE_SECONDS = 2
_DURATION_TOLERANCE_RATIO = 0.05

# Fields of the inspected metadata that a download must not receive: the results of another
# one, and the page of the video, which yt-dlp would extract again after a failure.
_EXCLUDED_METADATA = {
    "requested_downloads",
    "requested_formats",
    "_filename",
    "filename",
    "filepath",
    "webpage_url",
}


class _PartRejected(RuntimeError):
    """The server answered HTTP 416 to the request for one part of a media in parts."""

    def __init__(self, error: str, part: int) -> None:
        super().__init__(
            f"yt-dlp failed: {error} (part {part} of the media could not be downloaded)"
        )
        self.part = part


class _ConversionFailed(RuntimeError):
    """A subtitle was downloaded, but it could not be converted to SubRip."""


def _media_snapshot(metadata: dict[str, Any]) -> dict[str, Any]:
    """Return the inspected metadata without the fields that a download must not receive."""
    return {key: value for key, value in metadata.items() if key not in _EXCLUDED_METADATA}


def _audio_identity(track: dict[str, Any]) -> dict[str, Any]:
    """Return what distinguishes an audio format, so that its partial work is not mixed."""
    keys = ("format_id", "language", "format_note", "acodec", "asr", "audio_channels")
    return {key: track.get(key) for key in keys}


def _audio_track_name(result: dict[str, Any]) -> str:
    """Return the language of an audio file, with the ending of its name if it has one."""
    return " ".join(x for x in (result["language"], result["ending"]) if x)


def _audio_name(result: dict[str, Any]) -> str:
    """Identify an audio file: another one of the video can have the same language."""
    return f"{_audio_track_name(result)} ({result['codec_name']})"


def _check_duration(duration: float, expected: float | None, *, clip: bool) -> None:
    """Raise RuntimeError if a file is too short or, in a fragment, also too long."""
    if not expected:
        return
    tolerance = max(_DURATION_TOLERANCE_SECONDS, expected * _DURATION_TOLERANCE_RATIO)
    if duration < expected - tolerance:
        raise RuntimeError("The final file appears incomplete (shorter than expected)")
    if clip and duration > expected + tolerance:
        raise RuntimeError("The final fragment is longer than expected")


def _subtitle_origin(subtitle: dict[str, Any]) -> str:
    origin = "automatic" if subtitle["source"] == "automatic_captions" else "published"
    return f"Subtitles: {subtitle['language']} ({origin})"


def _partial_file(workdir: Path, video_id: str, part: int | None) -> Path | None:
    """Return the partial file that a rejected request was resuming, if there is one.

    For one part of a media in parts, it is the file of that part, and never the one with
    the parts already joined.
    """
    for path in workdir.glob(f"{video_id}.*.part"):
        if part is None:
            # The state file of yt-dlp marks a media in parts.
            if ".part-Frag" not in path.name and not path.with_suffix(".ytdl").exists():
                return path
        elif path.name.endswith(f".part-Frag{part}.part"):
            # Another track, already finished, can have left the file of a part that it skipped.
            if path.with_name(path.name.removesuffix(f"-Frag{part}.part")).exists():
                return path
    return None


def _finished_files(workdir: Path, video_id: str) -> list[Path]:
    """Return the media files that yt-dlp would reuse as complete: tracks and assembled files."""
    return [
        path
        for path in workdir.glob(f"{video_id}.*")
        if path.suffix not in {".part", ".ytdl"} and ".part-Frag" not in path.name
    ]


def _discard(workdir: Path, files: Iterable[Path]) -> None:
    """Delete media that must not be reused. If it is not possible, mark it for the next attempt."""
    mark = workdir / _UNUSABLE_MEDIA
    with contextlib.suppress(OSError):
        mark.touch()
    deleted = True
    for path in files:
        try:
            path.unlink()
        except OSError:
            deleted = False
    if deleted:
        # If the mark remains, the media is only downloaded again.
        with contextlib.suppress(OSError):
            mark.unlink()


def _delete_marked(workdir: Path, video_id: str) -> None:
    """Delete all the media if an earlier attempt marked it. Raise RuntimeError if it cannot."""
    mark = workdir / _UNUSABLE_MEDIA
    if not mark.exists():
        return
    try:
        for path in workdir.glob(f"{video_id}.*"):
            path.unlink()
    except OSError as exc:
        # Its message would include a private path.
        raise RuntimeError(
            "Could not delete the incomplete media of the previous attempt. "
            "Close the programs that use it and try again."
        ) from exc
    with contextlib.suppress(OSError):
        mark.unlink()


class DownloadEngine:
    """One engine per job. A cancelled engine is never reset or reused."""

    def __init__(
        self,
        status: Callable[[str], None],
        progress: Callable[[int, int, str], None],
        *,
        tools: ToolPaths | None = None,
    ) -> None:
        self.status = status
        # Fixed for the whole job, so every step runs the executables that were checked.
        self.tools = tools or ToolPaths.in_path()
        self.progress = progress
        self.cancel_event = threading.Event()
        self.runner = ProcessRunner(self.cancel_event)
        self.report: DownloadReport | None = None
        self.impersonation = "auto"
        self.retry_wait_seconds = RETRY_WAIT.default

    def missing_tools(self) -> list[str]:
        """Return the names of the required tools that were not found."""
        return self.tools.missing()

    def cancel(self) -> None:
        """Ask the running job to stop. It can be called from another thread."""
        self.cancel_event.set()

    def _wait(self, seconds: int, message: str) -> None:
        """Show a wait and make it, unless the job is cancelled."""
        self.status(message)
        if self.cancel_event.wait(seconds):
            raise Cancelled()

    def _retry_blocked(self, request: Callable[[], T]) -> T:
        """Make a request to YouTube and, if it is blocked, repeat it after the wait."""
        for _attempt in range(LIMIT_RETRIES):
            try:
                return request()
            except YouTubeBlocked as exc:
                self._wait(
                    self.retry_wait_seconds,
                    f"YouTube is rejecting requests ({exc.reason}). "
                    f"Trying again in {self.retry_wait_seconds} seconds…",
                )
                self.status("Trying again…")
        return request()

    def _run_resuming(
        self, request: Callable[[TrackMonitor], str], workdir: Path, video_id: str
    ) -> str:
        """Download media and recover the partial files whose resumption gets HTTP 416.

        A complete file only needs its end again, so that the server confirms its size. If
        that is also rejected, the file does not match the one of the server. Each file is
        shortened once and discarded once, also when a limit of YouTube repeats the download.

        FFmpeg can finish a track with a gap before it is stopped. So, after each request that
        fails, the tracks that it finished are deleted unless the next step of yt-dlp was read.
        """
        shortened: set[Path] = set()
        discarded: set[Path] = set()

        def recover(part: int | None) -> bool:
            path = _partial_file(workdir, video_id, part)
            if path is None or path in discarded:
                return False
            try:
                size = path.stat().st_size
                if size and path not in shortened:
                    os.truncate(path, size - 1)
                    shortened.add(path)
                    self.status("Checking the end of a file that was already downloaded…")
                else:
                    path.unlink()
                    discarded.add(path)
                    self.status("A partial file is not valid. Downloading it again…")
            except OSError:
                # Its message would include a private path; the original error is reported.
                return False
            return True

        def request_once() -> str:
            _delete_marked(workdir, video_id)
            reusable = {path.name for path in _finished_files(workdir, video_id)}
            tracks = TrackMonitor()
            try:
                return request(tracks)
            except Exception:
                reusable |= tracks.confirmed
                doubtful = [
                    path for path in _finished_files(workdir, video_id) if path.name not in reusable
                ]
                if doubtful:
                    _discard(workdir, doubtful)
                raise

        def attempt() -> str:
            while True:
                try:
                    return request_once()
                except RuntimeError as exc:
                    if not _RANGE_REJECTED.search(str(exc)):
                        raise
                    if not recover(exc.part if isinstance(exc, _PartRejected) else None):
                        raise

        return self._retry_blocked(attempt)

    def _run_range(self, request: Callable[[], str], workdir: Path, video_id: str) -> str:
        """Download a range, which FFmpeg does not resume, without using any failed attempt.

        FFmpeg can finish a file with a gap before it is stopped, and yt-dlp would accept it
        later as downloaded. If it cannot be deleted now, the mark makes the next attempt do it.
        """
        unfinished = workdir / _UNUSABLE_MEDIA

        def attempt() -> str:
            _delete_marked(workdir, video_id)
            unfinished.touch()
            try:
                output = request()
            except Exception:
                _discard(workdir, workdir.glob(f"{video_id}.*"))
                raise
            # If the mark remains, the range is only downloaded again.
            with contextlib.suppress(OSError):
                unfinished.unlink()
            return output

        return self._retry_blocked(attempt)

    def _accept(self, verify: Callable[[], None], workdir: Path, video_id: str) -> None:
        """Validate a file just assembled. If it is rejected, delete the media that produced it.

        The validation does not know which track is wrong. The subtitles are not deleted.
        """
        try:
            verify()
        except (RuntimeError, ValueError):
            # A program that could not be stopped also fails, but the file was not rejected.
            if not self.cancel_event.is_set():
                _discard(workdir, workdir.glob(f"{video_id}.*"))
            raise

    @staticmethod
    def _source_directory(
        directory: Path, name: str, prefs: Preferences, report: DownloadReport
    ) -> Path:
        if prefs.playlist_subfolder:
            directory = directory / safe_name(name)
            directory.mkdir(parents=True, exist_ok=True)
        report["directory"] = str(directory)
        return directory

    def _tool_locations(self) -> list[str]:
        """Make yt-dlp use the same copies as the application, whatever PATH contains."""
        arguments = []
        # yt-dlp looks for ffprobe next to ffmpeg. Copies in separate folders can only come
        # from PATH, where yt-dlp finds them by itself.
        if self.tools.ffmpeg and Path(self.tools.ffmpeg).parent == Path(self.tools.ffprobe).parent:
            arguments += ["--ffmpeg-location", self.tools.ffmpeg]
        if self.tools.deno:
            arguments += ["--js-runtimes", f"deno:{self.tools.deno}"]
        return arguments

    def _run(
        self,
        arguments: list[str],
        *,
        json_output: bool = False,
        current: int = 0,
        total: int = 1,
        workdir: Path | None = None,
        tracks: TrackMonitor | None = None,
    ) -> str:
        """Run yt-dlp. With a work folder, explain also the failures of FFmpeg."""
        challenge_failed = False
        error_reported = False
        merge_error = ""
        ffmpeg_errors = ErrorCollector(workdir) if workdir else None
        parts = PartMonitor() if workdir else None
        if ffmpeg_errors:
            # yt-dlp shows the FFmpeg output only in verbose mode. It includes private paths
            # and signed URLs, so only the cleaned errors leave this method.
            arguments = ["--verbose", "--ppa", f"Merger+ffmpeg_o:-loglevel {LOG_LEVEL}", *arguments]

        def on_line(line: str) -> None:
            nonlocal challenge_failed, error_reported, merge_error
            error_reported = error_reported or line.startswith("ERROR:")
            if player_challenge_failed(line):
                challenge_failed = True
            if tracks:
                tracks.add(line)
            if ffmpeg_errors:
                ffmpeg_errors.add(line)
                if line.startswith(_POSTPROCESSING_ERROR):
                    line = merge_error = ffmpeg_errors.explain(line)
            if json_output:
                return
            if too_many_requests(line):
                # Stop yt-dlp now: it would repeat a fragment many times without waiting.
                raise YouTubeBlocked(TOO_MANY_REQUESTS)
            rejected = _PART_REJECTED.search(line) if workdir else None
            if rejected:
                # Stop it also here: every repetition would get the same answer.
                error = rejected.group().partition(". ")[0]
                raise _PartRejected(error, int(rejected.group(1)))
            if parts:
                # After the limits: a part rejected with HTTP 429 is waited for, not lost.
                parts.add(line)
            match = re.search(r"^YTSD_PROGRESS:\s*([\d.]+)%$", line)
            if match:
                self.progress(current, total, match.group(1) + "%")
            elif (merge_error and line == merge_error) or line.startswith(
                ("ERROR:", "WARNING:", "[Merger]", "[VideoConvertor]")
            ):
                self.status(line[:500])

        try:
            return self.runner.run(
                [
                    self.tools.yt_dlp,
                    "--ignore-config",
                    "--encoding",
                    "utf-8",
                    *self._tool_locations(),
                    *(
                        ["--impersonate", self.impersonation]
                        if self.impersonation != "auto"
                        else []
                    ),
                    *arguments,
                ],
                capture_all=json_output,
                on_line=on_line,
            )
        except (YouTubeBlocked, _PartRejected, PartLost):
            raise
        except RuntimeError as exc:
            if parts and parts.lost:
                raise parts.lost from exc
            error = str(exc)
            if ffmpeg_errors and merge_error:
                # yt-dlp may try again after a failed merge, and end with an unrelated error.
                if _POSTPROCESSING_ERROR in error:
                    raise RuntimeError(ffmpeg_errors.explain(error)) from exc
                raise RuntimeError(
                    f"{merge_error} Next attempt: {clean(error, ffmpeg_errors.workdir)}"
                ) from exc
            if ffmpeg_errors and not error_reported and " failed: " in error:
                # Without an error line, the runner reports the last lines of the output. In
                # verbose mode they can include private paths and signed URLs.
                error = "yt-dlp failed: it stopped without reporting an error"
            if challenge_failed:
                # Lead with the actionable cause; keep yt-dlp's own error for diagnosis.
                raise RuntimeError(f"{PLAYER_CHALLENGE_HINT} Details: {error}") from exc
            if error != str(exc):
                raise RuntimeError(error) from exc
            raise

    def _metadata(
        self, url: str, flat: bool = False, *, check_formats: bool = True
    ) -> dict[str, Any]:
        args = [
            "--dump-single-json",
            "--skip-download",
            "--flat-playlist" if flat else "--no-playlist",
            # yt-dlp tests some formats, such as the HLS ones of recent videos, by requesting them.
            *([] if check_formats else ["--no-check-formats"]),
            url,
        ]
        try:
            data = self._run(args, json_output=True)
        except RuntimeError as exc:
            reason = block_reason(str(exc))
            if reason:
                raise YouTubeBlocked(reason) from exc
            raise
        try:
            # stderr shares the pipe; warnings may surround the single JSON line.
            for line in reversed(data.splitlines()):
                if line.startswith("{"):
                    result = json.loads(line)
                    if isinstance(result, dict):
                        return result
        except json.JSONDecodeError as exc:
            raise RuntimeError("Could not parse video metadata") from exc
        raise RuntimeError("yt-dlp returned no valid metadata")

    @staticmethod
    def _video_url(entry: Any) -> str:
        if not isinstance(entry, dict):
            raise ValueError("Unavailable playlist entry")
        url = str(entry.get("url") or "")
        if valid_youtube_url(url):
            return url
        vid = str(entry.get("id") or url)
        if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
            raise ValueError("Playlist entry has no valid link")
        return "https://www.youtube.com/watch?v=" + vid

    def _probe(self, path: Path) -> dict[str, Any]:
        """Return the streams and the container of a finished file."""
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError("No final media file was produced")
        output = self.runner.run(
            [
                self.tools.ffprobe,
                "-v",
                "error",
                "-show_format",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ],
            capture_all=True,
        )
        data: dict[str, Any] = json.loads(output)
        return data

    def _verify_media(
        self,
        path: Path,
        expected_duration: float | None,
        *,
        clip: bool = False,
        plan: TrackPlan | None = None,
    ) -> None:
        data = self._probe(path)
        kinds = [stream.get("codec_type") for stream in data.get("streams", [])]
        container = data.get("format", {})
        duration = float(container.get("duration") or 0)
        if (
            kinds.count("video") != 1
            or kinds.count("audio") != (len(plan.audios) if plan else 1)
            or duration <= 0
        ):
            expected_audio = len(plan.audios) if plan else 1
            raise RuntimeError(
                f"The final file must contain one video and exactly {expected_audio} "
                "valid audio track(s), with positive duration"
            )
        expected_container = "matroska" if plan and plan.container == "mkv" else "mp4"
        if expected_container not in str(container.get("format_name", "")).split(","):
            raise RuntimeError("The final file has the wrong container")
        if plan:
            streams = data.get("streams", [])
            audio = [x for x in streams if x.get("codec_type") == "audio"]
            subs = [x for x in streams if x.get("codec_type") == "subtitle"]
            if len(subs) != len(plan.subtitles):
                raise RuntimeError("Missing embedded subtitle tracks")
            for stream, language in zip(
                audio + subs,
                [a.detected_language for a in plan.audios]
                + [x["language"] for x in plan.subtitles],
                strict=False,
            ):
                tags = stream.get("tags", {})
                if tags.get("language", "und") != container_language(language):
                    raise RuntimeError("Incorrect container language tag")
                if language not in (tags.get("title"), tags.get("handler_name")):
                    raise RuntimeError("Incorrect track language metadata")
            if [i for i, x in enumerate(audio) if x.get("disposition", {}).get("default")] != [
                plan.default_index
            ]:
                raise RuntimeError("Incorrect default audio track")
            # MP4 uses the enabled flag for subtitle availability, not automatic rendering.
            # FFmpeg enables the first subtitle even when disposition is explicitly zero.
            if any(x.get("disposition", {}).get("forced") for x in subs) or (
                plan.container == "mkv"
                and any(x.get("disposition", {}).get("default") for x in subs)
            ):
                raise RuntimeError("Subtitles must be disabled by default")
        _check_duration(duration, expected_duration, clip=clip)

    def _verify_audio(
        self, path: Path, file: AudioFile, expected_duration: float | None, *, clip: bool
    ) -> None:
        """Raise RuntimeError if a finished audio file is not the expected one."""
        data = self._probe(path)
        streams = data.get("streams", [])
        if len(streams) != 1 or streams[0].get("codec_type") != "audio":
            raise RuntimeError("The final file must contain only one audio track")
        codec, container = ("aac", "m4a") if file.extension == "m4a" else ("opus", "ogg")
        if streams[0].get("codec_name") != codec:
            raise RuntimeError("The final file has the wrong audio codec")
        details = data.get("format", {})
        if container not in str(details.get("format_name", "")).split(","):
            raise RuntimeError("The final file has the wrong container")
        language = streams[0].get("tags", {}).get("language", "und")
        if language != container_language(file.language):
            raise RuntimeError("Incorrect container language tag")
        duration = float(details.get("duration") or 0)
        if duration <= 0:
            raise RuntimeError("The final file has no duration")
        _check_duration(duration, expected_duration, clip=clip)

    def _report_archived(
        self,
        report: DownloadReport,
        item: dict[str, Any],
        title: str,
        note: str = "track selection and format are not rechecked",
    ) -> None:
        item.update(status="archived", reason="Already recorded in this folder's archive")
        report["archived"].append(title)
        self.status(f"Already archived: {title} ({note})")

    def _skip_archived(
        self,
        entry: dict[str, Any],
        video_url: str,
        directory: Path,
        prefs: Preferences,
        report: DownloadReport,
        time_range: TimeRange | None,
    ) -> bool:
        """Report an entry of a queue that is already archived, without requesting it."""
        try:
            video_id = classify_url(video_url).video_id
        except ValueError:
            return False
        if not video_id:
            return False
        requested = (
            prefs.subtitle_languages if prefs.content == SUBTITLES else prefs.requested_audio
        )
        if prefs.content == VIDEO:
            archived = is_video_archived(directory, video_id, time_range)
        else:
            archived = requested == archived_languages(
                directory,
                prefs.content,
                video_id,
                time_range,
                requested,
                audio_quality=prefs.audio_quality,
            )
        if not archived:
            return False
        title = str(entry.get("title") or video_id)
        item: dict[str, Any] = {"url": video_url, "id": video_id, "title": title}
        if time_range:
            item["time_range"] = {"start": time_range.start, "end": time_range.end}
            title += f" [{time_range.key}s]"
        report["items"].append(item)
        if prefs.content == VIDEO:
            self._report_archived(report, item, title)
        elif prefs.content == AUDIO:
            self._report_archived_audio(report, item, title, requested)
        else:
            self._report_archived_subtitles(report, item, title, requested)
        return True

    def _download_one(
        self,
        video_url: str,
        index: int | None,
        directory: Path,
        prefs: Preferences,
        report: DownloadReport,
        number: int,
        total: int,
        time_range: TimeRange | None = None,
    ) -> None:
        # The check of the formats would request a part of the video.
        inspection = {} if prefs.content == VIDEO else {"check_formats": False}
        metadata = self._retry_blocked(lambda: self._metadata(video_url, **inspection))
        video_id = str(metadata.get("id") or "")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
            raise ValueError("Invalid video identifier")
        title = str(metadata.get("title") or video_id)
        if index is None:
            directory = self._source_directory(directory, title, prefs, report)
        item: dict[str, Any] = {"url": video_url, "id": video_id, "title": title}
        report["items"].append(item)
        range_suffix = f" [{time_range.key}s]" if time_range else ""
        prefix = f"{index:03d} - " if index is not None else ""
        name = FileName(title, video_id, prefix, range_suffix)
        title += range_suffix
        if time_range:
            item["time_range"] = {"start": time_range.start, "end": time_range.end}
        raw_duration = metadata.get("duration")
        duration = float(raw_duration) if isinstance(raw_duration, (int, float)) else None
        if time_range:
            duration = time_range.duration(duration)
        if prefs.content == AUDIO:
            self._download_audio_files(
                metadata,
                title,
                directory,
                name,
                prefs,
                report,
                item,
                number,
                total,
                time_range,
                duration,
            )
            return
        if prefs.content == SUBTITLES:
            self._download_subtitle_files(
                metadata, title, directory, name, prefs, report, item, time_range, duration
            )
            return
        if is_video_archived(directory, video_id, time_range):
            self._report_archived(report, item, title)
            return
        offered = metadata.get("formats") or []
        formats = accepted_formats(offered, prefs)
        plan = resolve_tracks(metadata, prefs)
        # Retain resumable work paths for callers of the original single-language API.
        # The UI always supplies explicit audio lists.
        explicit_tracks = (
            prefs.audio_languages is not None
            or bool(prefs.subtitle_languages)
            or prefs.container != "mp4"
        )
        choice = (
            plan.audios[0]
            if plan.audios
            else AudioChoice(
                None,
                "?",
                missing_audio_reason(
                    formats,
                    prefs.requested_audio,
                    offered=offered,
                    fallback=prefs.missing == "fallback",
                ),
                verified=False,
            )
        )
        fallback = plan.fallback
        original = select_audio(formats, "original", audio_quality=prefs.video_audio_quality)
        item.update(
            requested_language=prefs.requested_audio[0],
            requested_audio=list(prefs.requested_audio),
            requested_subtitles=list(prefs.subtitle_languages),
            missing_audio=list(plan.missing_audio),
            missing_subtitles=list(plan.missing_subtitles),
            included_audio=[
                dict(
                    format_id=a.format_id,
                    language=a.detected_language,
                    reason=a.reason,
                    verified=a.verified,
                )
                for a in plan.audios
            ],
            included_subtitles=[{k: x[k] for k in ("language", "source")} for x in plan.subtitles],
            failed_subtitles=[],
            default_audio_index=plan.default_index,
            original_audio={"language": original.detected_language, "verified": original.verified},
            container=plan.container,
            audio_language=choice.detected_language,
            verified=choice.verified and not fallback,
            fallback=fallback,
            reason=choice.reason,
        )
        self.status(
            f"Original/default audio: {original.detected_language} "
            f"({'verified' if original.verified else 'unverified extractor preference'})"
        )
        # The log only explains the languages that are missing because of a setting.
        missing_audio = [
            f"{x} ({missing_language_reason(offered, x)})"
            if select_audio(offered, x).format_id
            else x
            for x in plan.missing_audio
        ]
        for label, missing in (
            ("audio", missing_audio),
            ("subtitles", plan.missing_subtitles),
        ):
            if missing:
                self.status(f"WARNING: {title}: unavailable {label}: {', '.join(missing)}")
        video_format = select_video(formats, prefs.quality)
        if not choice.format_id or not video_format:
            reason = (
                choice.reason
                if not choice.format_id
                else "No independent video stream available at this quality"
            )
            item.update(status="omitted", reason=reason)
            report["omitted"].append(f"{title}: {reason}")
            self.status(f"Skipped: {title}: {reason}")
            return
        if metadata.get("is_live"):
            raise ValueError("Wait for the live stream to finish before downloading")
        selected_audio = next(f for f in formats if f.get("format_id") == choice.format_id)
        selected_video = next(f for f in formats if f.get("format_id") == video_format)
        item.update(
            video_details=describe_format(selected_video, audio=False),
            audio_details=describe_format(selected_audio, audio=True),
            audio_tracks=[
                describe_format(
                    next(f for f in formats if f.get("format_id") == a.format_id), audio=True
                )
                for a in plan.audios
            ],
        )
        identity = _audio_identity(selected_audio)
        if explicit_tracks:
            identity = {
                "audios": [
                    _audio_identity(next(f for f in formats if f.get("format_id") == a.format_id))
                    for a in plan.audios
                ],
                "subtitles": [(x["language"], x["source"]) for x in plan.subtitles],
                "container": plan.container,
                "default": plan.default_index,
            }
        profile = hashlib.sha256(
            json.dumps(
                [video_format, identity, time_range.key]
                if time_range
                else [video_format, identity],
                sort_keys=True,
            ).encode()
        ).hexdigest()[:12]
        workdir = directory / ".ytsd-work" / f"{video_id}-{profile}"
        workdir.mkdir(parents=True, exist_ok=True)
        staged = workdir / (
            f"{video_id}.final.{plan.container}" if explicit_tracks else f"{video_id}.mp4"
        )
        verification: dict[str, Any] = {"plan": plan} if explicit_tracks else {}
        if time_range:
            verification["clip"] = True
        failed_subtitles: list[dict[str, str]] = []
        ready = False
        # yt-dlp can produce this file directly, and an unfinished range could have a gap.
        if staged.exists() and not (workdir / _UNUSABLE_MEDIA).exists():
            try:
                self._verify_media(staged, duration, **verification)
                ready = True
            except Cancelled:
                raise
            except (RuntimeError, ValueError):
                # Only remove the invalid generated output in our private workdir.
                staged.unlink()
        self.status(
            f"Downloading: {title} | audio {', '.join(a.detected_language for a in plan.audios)}; "
            f"{plan.container.upper()}"
        )
        for subtitle in plan.subtitles:
            self.status(_subtitle_origin(subtitle))
        if not ready:
            # Download exactly the metadata whose language we inspected, without a second
            # extraction that could assign different suffixes to multilingual format IDs.
            snapshot = _media_snapshot(metadata)
            snapshot["formats"] = [
                f
                for f in formats
                if f.get("format_id") in {video_format, *(a.format_id for a in plan.audios)}
            ]
            info_file = workdir / "source.info.json"
            atomic_text(info_file, json.dumps(snapshot, ensure_ascii=False))
            args = download_args(
                video_url,
                workdir,
                video_format,
                choice.format_id,
                prefs.quality,
                index,
                info_file=info_file,
                time_range=time_range,
                audio_ids=tuple(str(a.format_id) for a in plan.audios),
                container="mkv" if explicit_tracks else "mp4",
                copy_streams=explicit_tracks,
            )

            def download_media(tracks: TrackMonitor | None = None) -> str:
                return self._run(args, current=number, total=total, workdir=workdir, tracks=tracks)

            if time_range:
                self._run_range(download_media, workdir, video_id)
            else:
                self._run_resuming(download_media, workdir, video_id)
            if explicit_tracks:
                subtitles, failed_subtitles = self._download_subtitles(
                    snapshot, workdir, plan.subtitles
                )
                plan = replace(plan, subtitles=tuple(subtitle for subtitle, _path in subtitles))
                verification["plan"] = plan
                item.update(
                    included_subtitles=[
                        {key: x[key] for key in ("language", "source")} for x in plan.subtitles
                    ],
                    failed_subtitles=failed_subtitles,
                )
                files = [path for _subtitle, path in subtitles]
                self._assemble(
                    snapshot, workdir, video_id, staged, plan, files, time_range, duration
                )
            self._accept(
                lambda: self._verify_media(staged, duration, **verification), workdir, video_id
            )
        self.runner.check_cancelled()
        destination = directory / name.complete(f".{plan.container}")
        if destination.exists():
            raise FileExistsError(
                f"{destination.name} already exists; review or move it before retrying"
            )
        publish_file(staged, destination)
        item.update(
            status="downloaded",
            output=str(destination),
            video_format=video_format,
            audio_format=choice.format_id,
        )
        self._record_video(directory, video_id, time_range)
        report["downloaded"].append(
            f"{title}: {', '.join(a.detected_language for a in plan.audios)} "
            f"({plan.container.upper()})"
        )
        if failed_subtitles:
            details = ", ".join(f"{x['language']} ({x['reason']})" for x in failed_subtitles)
            report["incomplete"].append(f"{title}: {details}")
            self.status(
                f"WARNING: {title}: published without subtitles that could not be downloaded: "
                f"{details}. To try them again, repeat the same source later with the same folder "
                f'and "{CONTENT_LABELS[SUBTITLES]}"'
            )
        try:
            shutil.rmtree(workdir)
        except OSError as exc:
            self.status(f"Download complete; could not clean temporary files: {exc}")

    def _record_video(self, directory: Path, video_id: str, time_range: TimeRange | None) -> None:
        """Archive a video already published. A failure must not present it as not downloaded."""
        try:
            remaining = archive_video(directory, video_id, time_range)
        except (OSError, ValueError) as exc:
            self._warn_not_recorded("video", exc)
            return
        for name, error in remaining.items():
            self.status(
                f"WARNING: could not delete {name}, whose records are also in the new archive: "
                f"{error.strerror or 'unknown error'}"
            )

    def _record_languages(
        self,
        directory: Path,
        content: str,
        video_id: str,
        time_range: TimeRange | None,
        requests: tuple[str, ...],
        *,
        audio_quality: str = COMPATIBLE_AUDIO,
    ) -> None:
        """Archive a file already published. A failure must not present it as not saved."""
        try:
            archive_languages(
                directory, content, video_id, time_range, requests, audio_quality=audio_quality
            )
        except (OSError, ValueError) as exc:
            self._warn_not_recorded(content, exc)

    def _warn_not_recorded(self, content: str, error: OSError | ValueError) -> None:
        # The message of a file error would include a private path.
        reason = error.strerror if isinstance(error, OSError) else "the archive is not valid UTF-8"
        self.status(
            f"WARNING: could not record the {content} as downloaded: {reason or 'unknown error'}"
        )

    def _report_archived_audio(
        self, report: DownloadReport, item: dict[str, Any], title: str, requested: tuple[str, ...]
    ) -> None:
        item.update(
            requested_audio=list(requested),
            audio_files=[{"requested": [x], "status": "archived"} for x in requested],
        )
        self._report_archived(report, item, title, f"audio: {', '.join(requested)}")

    def _archived_audio(
        self,
        formats: list[dict[str, Any]],
        directory: Path,
        video_id: str,
        time_range: TimeRange | None,
        requested: tuple[str, ...],
        audio_quality: str,
    ) -> tuple[str, ...]:
        """Return the requests already obtained, also with another quality that gives the same.

        The second ones are recorded, so the next time the video is not inspected for them.
        """
        by_quality = {
            quality: archived_languages(
                directory, AUDIO, video_id, time_range, requested, audio_quality=quality
            )
            for quality in AUDIO_QUALITIES
        }
        archived = by_quality[audio_quality]
        same = tuple(
            x
            for x in requested
            if x not in archived
            and any(x in languages for languages in by_quality.values())
            and same_audio_with_any_quality(formats, x)
        )
        if same:
            self._record_languages(
                directory, AUDIO, video_id, time_range, same, audio_quality=audio_quality
            )
        return tuple(x for x in requested if x in archived or x in same)

    def _download_audio_files(
        self,
        metadata: dict[str, Any],
        title: str,
        directory: Path,
        name: FileName,
        prefs: Preferences,
        report: DownloadReport,
        item: dict[str, Any],
        number: int,
        total: int,
        time_range: TimeRange | None,
        duration: float | None,
    ) -> None:
        """Save each selected audio language of a video as a file, without its video."""
        video_id = str(item["id"])
        requested = prefs.requested_audio
        quality = prefs.audio_quality
        offered = metadata.get("formats") or []
        formats = accepted_formats(offered, prefs)
        archived = self._archived_audio(
            formats, directory, video_id, time_range, requested, quality
        )
        if archived == requested:
            self._report_archived_audio(report, item, title, requested)
            return
        if metadata.get("is_live"):
            raise ValueError("Wait for the live stream to finish before downloading")
        files, missing = resolve_audio_files(formats, requested, quality, offered)
        # The audio that was already obtained is not missing, although the video lost it.
        unavailable = {x: reason for x, reason in missing.items() if x not in archived}
        original = select_audio(formats, "original", only_audio=True, audio_quality=quality)
        fallback = not files and not archived and prefs.missing == "fallback"
        if fallback:
            files, _missing = resolve_audio_files(formats, ("original",), quality)
            fallback = bool(files)
            archived = self._archived_audio(
                formats, directory, video_id, time_range, ("original",), quality
            )
        results: list[dict[str, Any]] = []
        for file in files:
            details = describe_format(file.track, audio=True)
            results.append(
                {
                    "requested": list(file.requests),
                    "language": file.language or "unknown",
                    "ending": file.ending,
                    "verified": file.choice.verified and not fallback,
                    "evidence": file.choice.reason,
                    "status": "not_processed",
                    **{key: details[key] for key in ("codec", "codec_name", "bitrate_kbps")},
                }
            )
        item.update(
            requested_audio=list(requested),
            missing_audio=list(unavailable),
            original_audio={"language": original.detected_language, "verified": original.verified},
            fallback=fallback,
            # The same dictionaries, so the report also has the results of a cancelled video.
            audio_files=[
                *results,
                *(
                    {"requested": [x], "status": "archived"}
                    for x in missing
                    if x not in unavailable
                ),
                *(
                    {"requested": [x], "status": "unavailable", "reason": reason}
                    for x, reason in unavailable.items()
                ),
            ],
        )
        evidence = "verified" if original.verified else "unverified extractor preference"
        without_original = select_audio(offered, "original", only_audio=True)
        self.status(
            f"Original/default audio: {original.detected_language} ({evidence})"
            if original.format_id
            else "Original/default audio: "
            + (NARRATOR_IGNORED if without_original.format_id else without_original.reason)
        )
        if unavailable:
            details_text = ", ".join(f"{x} ({reason})" for x, reason in unavailable.items())
            self.status(f"WARNING: {title}: unavailable audio: {details_text}")
        if not files and not archived:
            reason = missing_audio_reason(
                formats,
                requested,
                only_audio=True,
                offered=offered,
                fallback=prefs.missing == "fallback",
            )
            item.update(status="omitted", reason=reason)
            report["omitted"].append(f"{title}: {reason}")
            self.status(f"Skipped: {title}: {reason}")
            return
        self.status(f"Downloading only the audio: {title}")
        # Each file is a step of the progress, so the next one never moves the bar back.
        steps = total * max(1, len(files))
        for step, (file, result) in enumerate(
            zip(files, results, strict=True), (number - 1) * len(files) + 1
        ):
            # The archive has the requests, not the tracks: another one could have given this file
            # for the first time, because the video can offer new tracks.
            if set(file.requests) <= set(archived):
                result["status"] = "archived"
                self.status(f"Already archived: {title}: {_audio_name(result)}")
            else:
                label = f".{safe_name(file.language)}" if file.language else ""
                ending = f".{file.ending}" if file.ending else ""
                destination = directory / name.complete(f"{label}{ending}.{file.extension}")
                self.status(
                    f"Audio: {_audio_track_name(result)} ({result['codec_name']}, "
                    f"{result['bitrate_kbps'] or 'unknown'} kbps)"
                )
                self._save_audio(
                    metadata,
                    file,
                    destination,
                    title,
                    result,
                    step,
                    steps,
                    time_range,
                    duration,
                    quality,
                )
            self.progress(step, steps, "100%")
        self._report_audio_result(report, item, title, results)

    def _save_audio(
        self,
        metadata: dict[str, Any],
        file: AudioFile,
        destination: Path,
        title: str,
        result: dict[str, Any],
        step: int,
        steps: int,
        time_range: TimeRange | None,
        duration: float | None,
        audio_quality: str,
    ) -> None:
        """Download, publish and archive one audio file, and write what happened in its result.

        A failure only affects this file. Raise YouTubeBlocked if YouTube rejects every request.
        """
        if destination.exists():
            self._report_existing_file(result, destination)
            return
        video_id = str(metadata["id"])
        # The first element distinguishes this work from the one of a video.
        identity = [AUDIO, _audio_identity(file.track), time_range.key if time_range else ""]
        profile = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:12]
        workdir = destination.parent / ".ytsd-work" / f"{video_id}-{profile}"
        try:
            staged = self._prepare_audio(metadata, file, workdir, step, steps, time_range, duration)
            self.runner.check_cancelled()
            publish_file(staged, destination)
        except YouTubeBlocked as exc:
            result.update(status="failed", reason=exc.reason)
            raise
        except FileExistsError:
            # It appeared after the check.
            self._report_existing_file(result, destination)
        except (OSError, RuntimeError, ValueError) as exc:
            if isinstance(exc, PartLost):
                # Its message also recommends a lower quality, which does not apply here.
                reason = f"a part of the audio could not be downloaded: {exc.cause}"
            elif isinstance(exc, OSError):
                # Its message would include a private path.
                reason = f"file error: {exc.strerror or 'unknown'}"
            else:
                reason = str(exc)
            result.update(status="failed", reason=reason)
            self.status(f"WARNING: {title}: {_audio_name(result)} not saved: {reason}")
            return
        else:
            result.update(status="saved", output=str(destination))
            self._record_languages(
                destination.parent,
                AUDIO,
                video_id,
                time_range,
                file.requests,
                audio_quality=audio_quality,
            )
            self.status(f"Saved: {destination.name}")
        try:
            shutil.rmtree(workdir)
        except OSError as exc:
            self.status(f"WARNING: could not delete temporary files: {exc}")

    def _prepare_audio(
        self,
        metadata: dict[str, Any],
        file: AudioFile,
        workdir: Path,
        step: int,
        steps: int,
        time_range: TimeRange | None,
        duration: float | None,
    ) -> Path:
        """Return a valid file ready to publish, reusing the compatible work of an earlier try."""
        video_id = str(metadata["id"])
        clip = time_range is not None
        workdir.mkdir(parents=True, exist_ok=True)
        staged = workdir / f"{video_id}.final.{file.extension}"
        if staged.exists() and not (workdir / _UNUSABLE_MEDIA).exists():
            try:
                self._verify_audio(staged, file, duration, clip=clip)
                return staged
            except (RuntimeError, ValueError):
                staged.unlink()
        # Download exactly the inspected format, without a second extraction.
        info_file = workdir / "source.info.json"
        snapshot = {**_media_snapshot(metadata), "formats": [file.track]}
        atomic_text(info_file, json.dumps(snapshot, ensure_ascii=False))
        arguments = audio_args(workdir, str(file.choice.format_id), info_file, time_range)

        def download_media(tracks: TrackMonitor | None = None) -> str:
            return self._run(arguments, current=step, total=steps, workdir=workdir, tracks=tracks)

        if time_range:
            self._run_range(download_media, workdir, video_id)
        else:
            self._run_resuming(download_media, workdir, video_id)
        # Also for a file that is already M4A: YouTube delivers it in fragments.
        command = [
            self.tools.ffmpeg,
            "-nostdin",
            "-y",
            "-v",
            "level+error",
            "-i",
            str(workdir / f"{video_id}.{file.track.get('ext')}"),
            "-map",
            "0:a:0",
            "-c",
            "copy",
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-metadata:s:a:0",
            f"language={container_language(file.language)}",
            *(["-t", str(duration)] if time_range and duration else []),
            str(staged),
        ]
        errors = ErrorCollector(workdir)
        try:
            self.runner.run(command, on_line=errors.add)
        except RuntimeError as exc:
            raise RuntimeError(errors.explain(str(exc))) from exc
        self._accept(
            lambda: self._verify_audio(staged, file, duration, clip=clip), workdir, video_id
        )
        return staged

    @staticmethod
    def _report_audio_result(
        report: DownloadReport, item: dict[str, Any], title: str, results: list[dict[str, Any]]
    ) -> None:
        """Count the video according to the results of its files."""
        saved = [_audio_name(x) for x in results if x["status"] == "saved"]
        failures = "; ".join(
            f"{_audio_name(x)}: {x['reason']}" for x in results if x["status"] == "failed"
        )
        if saved:
            item["status"] = "downloaded"
            report["downloaded"].append(f"{title}: {', '.join(saved)}")
            if failures:
                report["incomplete"].append(f"{title}: {failures}")
        elif failures:
            raise RuntimeError(f"No audio was saved: {failures}")
        elif any(x["status"] == "existing" for x in results):
            item["status"] = "existing"
            report["existing"].append(title)
        else:
            item["status"] = "archived"
            report["archived"].append(title)

    def _download_subtitles(
        self, metadata: dict[str, Any], workdir: Path, subtitles: tuple[dict[str, Any], ...]
    ) -> tuple[list[tuple[dict[str, Any], Path]], list[dict[str, str]]]:
        """Return the subtitles with their files, and the ones that could not be downloaded."""
        downloaded = []
        failed = []
        # After a persistent limit, waiting for every other subtitle would be useless.
        limited = False
        for index, subtitle in enumerate(subtitles):
            language = str(subtitle["language"])
            ready = workdir / f"subtitle-{index}.ready.srt"
            reason = self._request_subtitle(
                metadata, workdir, subtitle, index, ready, wait=not limited
            )
            limited = limited or reason == TOO_MANY_REQUESTS
            if reason:
                failed.append({"language": language, "reason": reason})
            else:
                downloaded.append((subtitle, ready))
        return downloaded, failed

    def _request_subtitle(
        self,
        metadata: dict[str, Any],
        workdir: Path,
        subtitle: dict[str, Any],
        index: int,
        ready: Path,
        *,
        wait: bool,
    ) -> str:
        """Download one subtitle and, if YouTube limits it, repeat it after the wait.

        Without the wait it is requested once. Return why it could not be downloaded, if so.
        """
        reason = self._download_subtitle(metadata, workdir, subtitle, index, ready)
        for _attempt in range(LIMIT_RETRIES if wait else 0):
            if reason != TOO_MANY_REQUESTS:
                break
            self._wait(
                self.retry_wait_seconds,
                f"YouTube is limiting the subtitles ({reason}). "
                f"Trying {subtitle['language']} again in {self.retry_wait_seconds} seconds…",
            )
            reason = self._download_subtitle(metadata, workdir, subtitle, index, ready)
        return reason

    def _report_archived_subtitles(
        self, report: DownloadReport, item: dict[str, Any], title: str, requested: tuple[str, ...]
    ) -> None:
        item.update(
            requested_subtitles=list(requested),
            subtitle_files=[{"language": x, "status": "archived"} for x in requested],
        )
        self._report_archived(report, item, title, f"subtitles: {', '.join(requested)}")

    def _download_subtitle_files(
        self,
        metadata: dict[str, Any],
        title: str,
        directory: Path,
        name: FileName,
        prefs: Preferences,
        report: DownloadReport,
        item: dict[str, Any],
        time_range: TimeRange | None,
        duration: float | None,
    ) -> None:
        """Save each selected subtitle of a video as a file, without its video or audio."""
        video_id = str(item["id"])
        requested = prefs.subtitle_languages
        archived = archived_languages(directory, SUBTITLES, video_id, time_range, requested)
        if archived == requested:
            self._report_archived_subtitles(report, item, title, requested)
            return
        pending = tuple(x for x in requested if x not in archived)
        subtitles, missing = resolve_subtitles(metadata, replace(prefs, subtitle_languages=pending))
        results: list[dict[str, str]] = [
            {"language": x["language"], "source": x["source"], "status": "not_processed"}
            for x in subtitles
        ]
        item.update(
            requested_subtitles=list(requested),
            missing_subtitles=list(missing),
            # The same dictionaries, so the report also has the results of a cancelled video.
            subtitle_files=[
                *results,
                *({"language": language, "status": "archived"} for language in archived),
                *({"language": language, "status": "unavailable"} for language in missing),
            ],
        )
        if metadata.get("is_live"):
            raise ValueError("Wait for the live stream to finish before downloading")
        if not subtitles and not archived:
            reason = missing_subtitles_reason(metadata, prefs)
            item.update(status="omitted", reason=reason)
            report["omitted"].append(f"{title}: {reason}")
            self.status(f"Skipped: {title}: {reason}")
            return
        if missing:
            self.status(f"WARNING: {title}: unavailable subtitles: {', '.join(missing)}")
        for language in archived:
            self.status(f"Already archived: {title}: {language}")
        if subtitles:
            self.status(f"Downloading only the subtitles: {title}")
        # Nothing here is resumed, and a new name never finds the data of another attempt.
        workdir = directory / ".ytsd-work" / f"{video_id}-{uuid.uuid4().hex[:12]}"
        limited = delivered = False
        try:
            for index, (subtitle, result) in enumerate(zip(subtitles, results, strict=True)):
                language = str(subtitle["language"])
                destination = directory / name.complete(f".{language}.srt")
                if destination.exists():
                    self._report_existing_file(result, destination)
                    continue
                self.status(_subtitle_origin(subtitle))
                workdir.mkdir(parents=True, exist_ok=True)
                try:
                    ready = workdir / f"subtitle-{index}.ready.srt"
                    reason = self._request_subtitle(
                        _media_snapshot(metadata),
                        workdir,
                        subtitle,
                        index,
                        ready,
                        wait=not limited,
                    )
                    limited = limited or reason == TOO_MANY_REQUESTS
                    if not reason:
                        delivered = True
                        reason = self._publish_subtitle(ready, destination, time_range, duration)
                except FileExistsError:
                    # It appeared after the check.
                    self._report_existing_file(result, destination)
                    continue
                except (_ConversionFailed, ValueError):
                    delivered = True
                    reason = "it could not be converted to SRT"
                except OSError as exc:
                    # Its message would include a private path.
                    reason = f"file error: {exc.strerror or 'unknown'}"
                if reason:
                    result.update(status="failed", reason=reason)
                    self.status(f"WARNING: {title}: {language} not saved: {reason}")
                else:
                    result.update(status="saved", output=str(destination))
                    self._record_languages(
                        directory, SUBTITLES, video_id, time_range, tuple(subtitle["requests"])
                    )
                    self.status(f"Saved: {destination.name}")
        finally:
            if workdir.exists():
                try:
                    shutil.rmtree(workdir)
                except OSError as exc:
                    self.status(f"WARNING: could not delete temporary files: {exc}")
        saved = [x["language"] for x in results if x["status"] == "saved"]
        failures = ", ".join(
            f"{x['language']} ({x['reason']})" for x in results if x["status"] == "failed"
        )
        if limited and not delivered:
            # Every other request of a list would be of the same kind.
            raise YouTubeBlocked(failures)
        if saved:
            item["status"] = "downloaded"
            report["downloaded"].append(f"{title}: {', '.join(saved)} (SRT)")
            if failures:
                report["incomplete"].append(f"{title}: {failures}")
        elif failures:
            raise RuntimeError(f"No subtitles were saved: {failures}")
        elif any(x["status"] == "existing" for x in results):
            item["status"] = "existing"
            report["existing"].append(title)
        else:
            item["status"] = "archived"
            report["archived"].append(title)

    def _report_existing_file(self, result: dict[str, Any], destination: Path) -> None:
        result.update(status="existing", output=str(destination))
        self.status(f"Already in the folder, not changed: {destination.name}")

    @staticmethod
    def _publish_subtitle(
        ready: Path, destination: Path, time_range: TimeRange | None, duration: float | None
    ) -> str:
        """Publish a converted subtitle, clipped to its range. Return why not, if so.

        Raise ValueError if it is not valid SubRip, and FileExistsError if the file exists.
        """
        text = ready.read_text(encoding="utf-8-sig")
        start = time_range.start if time_range else 0
        clipped = clip_subrip(text, start, start + duration if time_range and duration else None)
        if not has_text(clipped):
            return "it has no text in the range" if time_range else "it has no text"
        staged = ready.with_suffix(".final")
        staged.write_text(clipped, encoding="utf-8")
        publish_file(staged, destination)
        return ""

    def _download_subtitle(
        self,
        metadata: dict[str, Any],
        workdir: Path,
        subtitle: dict[str, Any],
        index: int,
        ready: Path,
    ) -> str:
        """Download and convert one subtitle. Return why it could not be downloaded, if so."""
        if ready.is_file():
            return ""
        language = subtitle["language"]
        name = f"subtitle-{index}"
        converted = workdir / f"{name}.{language}.srt"
        # yt-dlp would accept part of a conversion, and loses cues when it resumes fragments.
        for path in workdir.glob(f"{name}.{language}.*"):
            path.unlink()
        snapshot = dict(metadata)
        snapshot["subtitles"] = {language: subtitle["formats"]}
        snapshot["automatic_captions"] = {}
        info = workdir / f"{name}.info.json"
        atomic_text(info, json.dumps(snapshot, ensure_ascii=False))
        error: RuntimeError | None = None
        try:
            output = self._run(
                [
                    "--load-info-json",
                    str(info),
                    "--skip-download",
                    # Otherwise, yt-dlp could request a part of the media to test its format.
                    "--no-check-formats",
                    # Without it, yt-dlp does not say why a subtitle failed.
                    "--ignore-errors",
                    # Otherwise, a subtitle in fragments could lose some of them silently.
                    "--abort-on-unavailable-fragments",
                    *FRAGMENT_RETRY_ARGS,
                    "--write-subs",
                    "--sub-langs",
                    language,
                    "--sub-format",
                    "srt/vtt/ttml/best",
                    "--convert-subs",
                    "srt",
                    "-P",
                    str(workdir),
                    "-o",
                    f"{name}.%(ext)s",
                ]
            )
        except YouTubeBlocked as exc:
            return exc.reason
        except RuntimeError as exc:
            self.runner.check_cancelled()
            error = exc
            output = str(exc)
        received = [
            path
            for path in workdir.glob(f"{name}.*")
            if path.name.startswith(f"{name}.{language}.")
            # The others are parts of an incomplete download.
            and path.suffix.removeprefix(".") in SUBTITLE_FORMATS
        ]
        if received and (error or not converted.is_file()):
            raise _ConversionFailed(f"Subtitle conversion failed: {language}") from error
        if not received:
            return subtitle_failure(output)
        # Only a complete conversion gets this name, so a later attempt can trust it.
        converted.replace(ready)
        return ""

    def _assemble(
        self,
        metadata: dict[str, Any],
        workdir: Path,
        video_id: str,
        staged: Path,
        plan: TrackPlan,
        downloaded_subtitles: list[Path],
        time_range: TimeRange | None,
        duration: float | None,
    ) -> None:
        subtitle_files = []
        for index, path in enumerate(downloaded_subtitles):
            if time_range:
                clipped = workdir / f"subtitle-{index}.clip.srt"
                atomic_text(
                    clipped,
                    clip_subrip(
                        path.read_text(encoding="utf-8-sig"),
                        time_range.start,
                        time_range.start + duration if duration else None,
                    ),
                )
                path = clipped
            subtitle_files.append(path)
        command = [
            self.tools.ffmpeg,
            "-nostdin",
            "-y",
            "-v",
            "level+error",
            "-i",
            str(workdir / f"{video_id}.mkv"),
        ]
        for path in subtitle_files:
            command += ["-f", "srt", "-i", str(path)]
        command += ["-map", "0:v:0"]
        for index in range(len(plan.audios)):
            command += ["-map", f"0:a:{index}"]
        for index in range(len(subtitle_files)):
            command += ["-map", f"{index + 1}:s:0"]
        command += ["-c", "copy", "-map_metadata", "-1"]
        if plan.container == "mp4":
            formats = metadata.get("formats") or []
            video = next(
                f
                for f in formats
                if f.get("vcodec") not in {None, "none"} and f.get("acodec") == "none"
            )
            if str(video.get("vcodec", "")).split(".")[0] not in {
                "avc1",
                "h264",
                "av01",
                "av1",
                "hvc1",
                "hev1",
                "hevc",
                "vp09",
                "vp9",
            }:
                command += ["-c:v", "libx264", "-crf", "18", "-preset", "medium"]
            for index, choice in enumerate(plan.audios):
                audio = next(f for f in formats if f.get("format_id") == choice.format_id)
                if str(audio.get("acodec", "")).split(".")[0] not in {
                    "mp4a",
                    "aac",
                    "opus",
                    "mp3",
                    "ac3",
                    "eac3",
                    "alac",
                }:
                    command += [f"-c:a:{index}", "aac", f"-b:a:{index}", "192k"]
        if subtitle_files:
            command += ["-c:s", "srt" if plan.container == "mkv" else "mov_text"]
        for kind, languages in (
            ("a", [a.detected_language for a in plan.audios]),
            ("s", [x["language"] for x in plan.subtitles]),
        ):
            for index, language in enumerate(languages):
                # Preserve the full regional tag in title; ISO 639-2 in language for players.
                iso = container_language(language)
                command += [
                    f"-metadata:s:{kind}:{index}",
                    f"language={iso}",
                    f"-metadata:s:{kind}:{index}",
                    f"title={language}",
                    f"-metadata:s:{kind}:{index}",
                    f"handler_name={language}",
                    f"-disposition:{kind}:{index}",
                    "default" if kind == "a" and index == plan.default_index else "0",
                ]
        if time_range and duration:
            command += ["-t", str(duration)]
        command += [str(staged)]
        errors = ErrorCollector(workdir)
        try:
            self.runner.run(command, on_line=errors.add)
        except RuntimeError as exc:
            raise RuntimeError(errors.explain(str(exc))) from exc

    def _report_not_processed(
        self, report: DownloadReport, videos: list[tuple[Any, int | None]], first: int
    ) -> None:
        """List the entries of a queue that were not requested because of a block."""
        for number, (entry, _index) in enumerate(videos, first):
            try:
                video_url = self._video_url(entry)
            except ValueError:
                video_url = f"Entry {number}"
            report["not_processed"].append(video_url)
            item: dict[str, Any] = {"url": video_url, "status": "not_processed"}
            time_range = entry.get("time_range") if isinstance(entry, dict) else None
            if isinstance(time_range, TimeRange):
                item["time_range"] = {"start": time_range.start, "end": time_range.end}
            report["items"].append(item)
        self.status(f"The list stops here: {len(videos)} videos were not requested")

    def download(
        self,
        url: str | DownloadRequest | list[str] | list[DownloadRequest],
        directory: Path,
        playlist: bool,
        prefs: Preferences,
        *,
        batch_name: str | None = None,
    ) -> DownloadReport:
        """Download a video, a playlist or a batch of videos and return the report."""
        prefs.validate()
        self.impersonation = prefs.impersonation
        self.retry_wait_seconds = prefs.retry_wait_seconds
        single_range = None
        if isinstance(url, DownloadRequest):
            single_range = url.time_range
            if playlist and single_range:
                raise ValueError("Playlists do not support time ranges")
            url = url.url
        requests: list[DownloadRequest] = []
        if isinstance(url, list):
            if playlist or not url:
                raise ValueError("A batch must contain individual video links")
            for link in url:
                request = link if isinstance(link, DownloadRequest) else DownloadRequest(link)
                if classify_url(request.url).kind != "video":
                    raise ValueError("A batch must contain individual video links")
                requests.append(request)
        elif not valid_youtube_url(url):
            raise ValueError("Enter a valid YouTube HTTP(S) link")
        directory.mkdir(parents=True, exist_ok=True)
        report_path = create_report_file(directory, datetime.now().astimezone())
        report: DownloadReport = {
            "schema_version": 3,
            "impersonation": prefs.impersonation,
            "content": prefs.content,
            "downloaded": [],
            "archived": [],
            "existing": [],
            "omitted": [],
            "failed": [],
            "incomplete": [],
            "not_processed": [],
            "items": [],
            "directory": str(directory),
            "state": "running",
            "error": "",
            "report_path": str(report_path),
        }
        self.report = report
        try:
            write_report(report)
            self.runner.check_cancelled()
            missing = self.missing_tools()
            if missing:
                raise RuntimeError("Missing tools: " + ", ".join(missing))
            if prefs.impersonation != "auto":
                targets = ToolManager(self.cancel_event).impersonation_targets(self.tools.yt_dlp)
                if prefs.impersonation not in targets:
                    raise ValueError(
                        "Impersonation profile unavailable. Choose Automatic in "
                        f"{ADVANCED_SETTINGS_LABEL} > {IMPERSONATION_LABEL}, or update yt-dlp."
                    )
            videos: list[tuple[Any, int | None]]
            if isinstance(url, list):
                directory = self._source_directory(
                    directory, batch_name or "Imported videos", prefs, report
                )
                videos = [
                    ({"url": request.url, "time_range": request.time_range}, i)
                    for i, request in enumerate(requests, 1)
                ]
            elif playlist:
                self.status("Reading playlist…")
                listing = self._retry_blocked(lambda: self._metadata(url, flat=True))
                entries = listing.get("entries") or []
                directory = self._source_directory(
                    directory, str(listing.get("title") or "Playlist"), prefs, report
                )
                if not entries:
                    raise RuntimeError("The playlist is empty or unavailable")
                videos = [(entry, i) for i, entry in enumerate(entries, 1)]
            else:
                videos = [({"url": url, "time_range": single_range}, None)]
            requested = False
            for number, (entry, index) in enumerate(videos, 1):
                self.runner.check_cancelled()
                video_url = f"Entry {number}"
                first_item = len(report["items"])
                time_range = (
                    entry.get("time_range") if isinstance(entry, dict) and not playlist else None
                )
                try:
                    video_url = self._video_url(entry)
                    if index is None or not self._skip_archived(
                        entry, video_url, directory, prefs, report, time_range
                    ):
                        if requested and prefs.video_pause_seconds:
                            self._wait(
                                prefs.video_pause_seconds,
                                f"Video {number} of {len(videos)} starts in "
                                f"{prefs.video_pause_seconds} seconds…",
                            )
                        requested = True
                        self.status(f"Analyzing video {number} of {len(videos)}…")
                        self._download_one(
                            video_url,
                            index,
                            directory,
                            prefs,
                            report,
                            number,
                            len(videos),
                            time_range=time_range,
                        )
                except Cancelled:
                    if len(report["items"]) > first_item:
                        report["items"][-1]["status"] = "cancelled"
                    raise
                except Exception as exc:
                    report["failed"].append(f"{video_url}: {exc}")
                    if len(report["items"]) > first_item:
                        report["items"][-1].update(status="failed", error=str(exc))
                    else:
                        failed_item: dict[str, Any] = {
                            "url": video_url,
                            "status": "failed",
                            "error": str(exc),
                        }
                        if time_range:
                            failed_item["time_range"] = {
                                "start": time_range.start,
                                "end": time_range.end,
                            }
                        report["items"].append(failed_item)
                    self.status(f"Video {number} failed: {exc}")
                    if isinstance(exc, YouTubeBlocked):
                        report["error"] = str(exc)
                        remaining = videos[number:]
                        if remaining:
                            self._report_not_processed(report, remaining, number + 1)
                            report["state"] = "stopped"
                            return report
                finally:
                    write_report(report)
                self.progress(number, len(videos), "100%")
            self.runner.check_cancelled()
            report["state"] = "completed_with_errors" if report["failed"] else "completed"
            return report
        except Cancelled:
            report["state"] = "cancelled"
            raise
        except Exception as exc:
            report["state"] = "failed"
            report["error"] = str(exc)
            raise
        finally:
            write_report(report)
