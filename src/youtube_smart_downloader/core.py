"""Pure download planning and language-selection helpers.

No network calls or GUI imports live here, making the risky decisions testable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import platforms
from .languages import LANGUAGE_NAMES
from .limits import FRAGMENT_RETRY_SECONDS, RETRY_WAIT, VIDEO_PAUSE
from .requests import TimeRange

LANGUAGES = {
    "es-ES": "Spanish (Spain)",
    "es-419": "Spanish (Latin America)",
    "es": "Spanish (any region)",
    "en": "English",
    "original": "Original / default",
    "auto": "Automatic",
}
SUBTITLE_FORMATS = frozenset({"srt", "vtt", "ttml", "srv3", "json3"})
FRAGMENT_RETRY_ARGS = ("--retry-sleep", f"fragment:{FRAGMENT_RETRY_SECONDS}")
# Characters of a title in a file or folder name, with the range of a fragment included.
MAX_NAME_LENGTH = 100
# Bytes in UTF-8 of a complete name, with its extension, that Linux and macOS admit.
MAX_NAME_BYTES = 255
NO_AUDIO_TRACKS = "No independent audio tracks"
IN_A_SUPPORTED_FORMAT = "in a supported format (AAC or Opus)"
NARRATOR_IGNORED = "Its narrator tracks are ignored"

# Names of controls that the messages also mention.
ADVANCED_SETTINGS_LABEL = "Advanced settings"
MISSING_AUDIO_LABEL = "If no requested audio"
FALLBACK_LABEL = "Use original/default"
IMPERSONATION_LABEL = "Impersonation"
IGNORE_NARRATOR_LABEL = "Ignore narrator tracks"
AUTOMATIC_SUBTITLES_LABEL = "Allow automatic subtitles"

# What to download, and the names of the choices in the main window.
VIDEO = "video"
AUDIO = "audio"
SUBTITLES = "subtitles"
CONTENT_LABELS = {VIDEO: "Video", AUDIO: "Audio only", SUBTITLES: "Subtitles only"}
QUALITY = {"best": None, "1080": 1080, "720": 720, "480": 480}

# How to choose between the audio tracks of a language, after avoiding a compressed dynamic range.
COMPATIBLE_AUDIO = "compatible"  # AAC first, and then the highest bitrate.
BEST_AUDIO = "best"  # Only the highest bitrate.
AUDIO_QUALITIES = (COMPATIBLE_AUDIO, BEST_AUDIO)

# Language preference that yt-dlp gives only to the original audio.
ORIGINAL_LANGUAGE_PREFERENCE = 10

# Endings of the names of audio files that would otherwise have the name of another track.
ORIGINAL_ENDING = "original"
AUTOMATIC_ENDING = "automatic"


def describe_format(track: dict[str, Any], *, audio: bool) -> dict[str, Any]:
    """Keep technical metadata and add a description without guessing from format IDs."""
    codec = str(track.get("acodec" if audio else "vcodec") or "unknown")
    names = {
        "avc1": "H.264",
        "h264": "H.264",
        "av01": "AV1",
        "vp09": "VP9",
        "vp9": "VP9",
        "hvc1": "H.265",
        "hev1": "H.265",
        "hevc": "H.265",
        "mp4a": "AAC",
        "aac": "AAC",
        "opus": "Opus",
        "vorbis": "Vorbis",
    }
    friendly = next(
        (value for key, value in names.items() if codec.lower().split(".")[0] == key), codec
    )
    details = {
        "id": str(track.get("format_id") or "unknown"),
        "codec": codec,
        "codec_name": friendly,
        "container": track.get("ext"),
        "bitrate_kbps": track.get("abr" if audio else "tbr"),
    }
    if audio:
        language = str(track.get("language") or "unknown")
        label = LANGUAGES.get(language, language)
        channels = track.get("audio_channels")
        details.update(language=language, channels=channels)
        parts = [
            label,
            friendly,
            f"{details['bitrate_kbps']} kbps"
            if details["bitrate_kbps"] is not None
            else "Unknown bitrate",
            f"{channels} channels" if channels is not None else "Unknown channels",
        ]
    else:
        width, height, fps = track.get("width"), track.get("height"), track.get("fps")
        details.update(width=width, height=height, fps=fps)
        resolution = (
            f"{width}x{height}"
            if width and height
            else f"{height}p"
            if height
            else "Unknown resolution"
        )
        parts = [resolution, f"{fps} fps" if fps is not None else "Unknown frame rate", friendly]
    details["description"] = " | ".join(parts)
    return details


@dataclass(frozen=True)
class Preferences:
    """Choices of the user that apply to every item of a job."""

    language: str = "es"
    missing: str = "skip"  # skip or fallback
    quality: str = "best"
    playlist_subfolder: bool = True  # Legacy settings key; applies to every input type.

    audio_languages: tuple[str, ...] | None = None
    subtitle_languages: tuple[str, ...] = ()
    default_audio: str | None = None
    automatic_subtitles: bool = False
    container: str = "mkv"
    impersonation: str = "auto"
    retry_wait_seconds: int = RETRY_WAIT.default
    video_pause_seconds: int = VIDEO_PAUSE.default
    content: str = VIDEO  # A key of CONTENT_LABELS. The settings file does not store it.
    audio_quality: str = COMPATIBLE_AUDIO  # Only for AUDIO.
    video_audio_quality: str = BEST_AUDIO  # Only for VIDEO.
    ignore_narrator_tracks: bool = True

    @property
    def requested_audio(self) -> tuple[str, ...]:
        """Return the audio languages, including the ones from older settings."""
        return self.audio_languages if self.audio_languages is not None else (self.language,)

    def validate(self) -> None:
        """Raise ValueError if any choice is invalid or inconsistent."""
        if not valid_impersonation(self.impersonation):
            raise ValueError("Invalid impersonation profile")
        if not RETRY_WAIT.valid(self.retry_wait_seconds):
            raise ValueError("Invalid wait before trying again")
        if not VIDEO_PAUSE.valid(self.video_pause_seconds):
            raise ValueError("Invalid pause between videos")
        if not self.requested_audio or any(
            not valid_language(x, audio=True) for x in self.requested_audio
        ):
            raise ValueError("Choose at least one valid audio language")
        if any(not valid_language(x) for x in self.subtitle_languages):
            raise ValueError("Invalid subtitle language")
        if self.content not in CONTENT_LABELS:
            raise ValueError("Unknown content to download")
        if self.content == SUBTITLES and not self.subtitle_languages:
            raise ValueError("Choose at least one subtitle language")
        if self.default_audio and self.default_audio not in self.requested_audio:
            raise ValueError("Default audio must be among requested languages")
        if self.container not in {"mp4", "mkv"}:
            raise ValueError("Unknown container")
        if self.audio_languages is None and self.language not in LANGUAGES:
            raise ValueError("Unknown audio language")
        if self.missing not in {"skip", "fallback"}:
            raise ValueError("Unknown missing-language policy")
        if self.quality not in QUALITY:
            raise ValueError("Unknown quality")
        if not {self.audio_quality, self.video_audio_quality} <= set(AUDIO_QUALITIES):
            raise ValueError("Unknown audio quality")


@dataclass(frozen=True)
class AudioChoice:
    """Audio format selected for a language, and why."""

    format_id: str | None
    detected_language: str
    reason: str
    verified: bool


def valid_youtube_url(url: str) -> bool:
    """Check that the URL is HTTP(S) and belongs to YouTube."""
    try:
        parsed = urlparse(url.strip())
        domain = (parsed.hostname or "").lower()
        return parsed.scheme in {"https", "http"} and (
            domain
            in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
        )
    except ValueError:
        return False


def safe_name(value: str, suffix: str = "", *, reserved_bytes: int = 0) -> str:
    """Convert text into a file or folder name that is valid on the three systems.

    The suffix must be valid in a name. It is always complete: only the text is shortened.

    Args:
        value: Text, such as a title.
        suffix: End of the name.
        reserved_bytes: Size of what the caller adds to the name. It is only used outside
            Windows, whose names have no limit in bytes.
    """
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value + suffix).strip(" .")
    if len(name) > MAX_NAME_LENGTH:
        name = name[: MAX_NAME_LENGTH - len(suffix)].rstrip(" .") + suffix
    name = name or "Playlist"
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", name, re.I):
        name = "_" + name
    limit = MAX_NAME_BYTES - reserved_bytes
    if not platforms.on_windows() and len(name.encode()) > limit:
        room = max(0, limit - len(suffix.encode()))
        text = name.removesuffix(suffix).encode()[:room].decode(errors="ignore")
        name = text.rstrip(" .") + suffix
    return name


@dataclass(frozen=True)
class FileName:
    """Parts of the names of the files of a video."""

    title: str
    video_id: str
    prefix: str = ""  # Position in a list.
    suffix: str = ""  # Range of a fragment.

    def complete(self, ending: str) -> str:
        """Return the name with its ending, such as ".es.srt". Only the title is shortened."""
        ending = f" [{self.video_id}]{ending}"
        reserved = len((self.prefix + ending).encode())
        return self.prefix + safe_name(self.title, self.suffix, reserved_bytes=reserved) + ending


def _is_hls(track: dict[str, Any]) -> bool:
    return str(track.get("protocol") or "").startswith("m3u8")


def select_video(formats: list[dict[str, Any]], quality: str) -> str | None:
    """Return the best video-only format within the quality limit, if there is one.

    HLS goes after the other formats of the same height and frame rate: it is stored as
    MPEG-TS, and FFmpeg can fail to merge it.
    """
    ceiling = QUALITY[quality]
    options = [
        f
        for f in formats
        if f.get("vcodec") not in {None, "none"}
        and f.get("acodec") == "none"
        and f.get("format_id")
        and (ceiling is None or (f.get("height") is not None and f["height"] <= ceiling))
    ]
    if not options:
        return None
    options.sort(
        key=lambda f: (f.get("height") or 0, f.get("fps") or 0, not _is_hls(f), f.get("tbr") or 0)
    )
    return str(options[-1]["format_id"])


def normalize_language(value: object) -> str:
    """Return the language code in lowercase with hyphens, or an empty string."""
    if not isinstance(value, str):
        return ""
    return value.strip().lower().replace("_", "-")


def language_matches(actual: str, requested: str) -> bool:
    """Check whether a track language satisfies the requested one."""
    actual = normalize_language(actual)
    requested = normalize_language(requested)
    if requested == "es":
        return actual == "es" or actual.startswith("es-")
    if requested == "es-es":
        return actual == "es-es"
    if requested == "es-419":
        return actual == "es-419" or actual.startswith("es-419-")
    return actual == requested or actual.startswith(requested + "-")


def _is_narrator_track(track: dict[str, Any]) -> bool:
    """Tell whether yt-dlp describes the track as descriptive audio.

    A direct format has both marks, and an HLS one only the note.
    """
    return normalize_language(track.get("language")).split("-")[-1] == "desc" or bool(
        re.search(r"\bdescriptive\b", str(track.get("format_note") or ""), re.IGNORECASE)
    )


def _spoken_language(track: dict[str, Any]) -> str:
    """Return the language and region of a track, without the mark of a narrator."""
    return re.sub(r"(?:^|[-_])desc$", "", str(track.get("language") or "").strip(), flags=re.I)


def accepted_formats(offered: list[dict[str, Any]], prefs: Preferences) -> list[dict[str, Any]]:
    """Return the formats of a video without the narrator tracks, if they are ignored.

    The selection only receives these ones, so none of its rules considers a narrator.
    """
    if not prefs.ignore_narrator_tracks:
        return offered
    ignored = {id(f) for f in _audio_tracks(offered) if _is_narrator_track(f)}
    return [f for f in offered if id(f) not in ignored]


def _original_track(track: dict[str, Any]) -> bool:
    # Do not treat notes such as "not original" or "originality" as evidence.
    return (
        track.get("language_preference") == ORIGINAL_LANGUAGE_PREFERENCE
        or bool(
            re.search(
                r"(?:^|[,;\s])\(original\)(?:$|[,;\s])", str(track.get("format_note", "")), re.I
            )
        )
        or str(track.get("format_note", "")).strip().lower() == "original"
    )


def _audio_tracks(formats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        f
        for f in formats
        if f.get("acodec") not in {None, "none"}
        and f.get("vcodec") == "none"
        and f.get("format_id")
    ]


# "mp4a" is also the name of other codecs in MP4, such as E-AC-3 (mp4a.a6).
_AAC = re.compile(r"aac|mp4a(?:\.(?:40|66|67|68)(?:\..*)?)?", re.IGNORECASE)


def audio_file_format(track: dict[str, Any]) -> str | None:
    """Return the extension of the file that admits the audio without converting it, if any."""
    codec = str(track.get("acodec") or "")
    if _AAC.fullmatch(codec):
        return "m4a"
    return "opus" if codec.lower() == "opus" else None


def _compressed_dynamic_range(track: dict[str, Any]) -> bool:
    # yt-dlp writes both marks. Either one is enough, in case the other one changes.
    # It can add a number to the identifier, as in "251-drc-1".
    identifier = str(track.get("format_id") or "").lower().split("-")
    notes = str(track.get("format_note") or "").lower().split(",")
    return "drc" in identifier or "drc" in (note.strip() for note in notes)


def _audio_quality_key(
    track: dict[str, Any], audio_quality: str
) -> tuple[bool, bool, float, float]:
    """Return the key that orders the tracks that satisfy one request, the best one last.

    A track with a compressed dynamic range (DRC) goes after any other one, because it does not
    sound like the original.
    """
    preferred = audio_quality == COMPATIBLE_AUDIO and audio_file_format(track) == "m4a"
    return (
        not _compressed_dynamic_range(track),
        preferred,
        track.get("abr") or 0,
        track.get("tbr") or 0,
    )


def _language_label(language: str) -> str:
    names = {normalize_language(code): name for code, name in LANGUAGE_NAMES.items()}
    return names.get(normalize_language(language)) or language


def _track_label(language: str) -> str:
    # The names say "any region", which is not true of a track with a generic label.
    return _language_label(language).replace("any region", "no region")


def missing_language_reason(
    offered: list[dict[str, Any]], request: str, *, only_audio: bool = False
) -> str:
    """Explain why no accepted format satisfies a request.

    If one of all the offered formats does, the ignored narrator tracks are the cause.
    """
    choice = select_audio(offered, request, only_audio=only_audio)
    if not choice.format_id:
        return choice.reason
    return (
        f'{NARRATOR_IGNORED}. To use them, turn off "{IGNORE_NARRATOR_LABEL}" '
        f"in {ADVANCED_SETTINGS_LABEL}"
    )


def missing_audio_reason(
    formats: list[dict[str, Any]],
    requested: tuple[str, ...],
    *,
    only_audio: bool = False,
    offered: list[dict[str, Any]] | None = None,
    fallback: bool = False,
) -> str:
    """Explain why no requested audio language could be selected, and what to change.

    The offered formats also have the ignored narrator tracks. With the fallback, the original
    audio could not be selected either.
    """
    offered = formats if offered is None else offered
    if not _audio_tracks(offered):
        return NO_AUDIO_TRACKS

    def found(candidates: list[dict[str, Any]], request: str, *, any_codec: bool = False) -> bool:
        choice = select_audio(candidates, request, only_audio=only_audio and not any_codec)
        return choice.format_id is not None

    tracks = _audio_tracks(formats)
    # Turning the setting off would give these ones.
    narrated = [x for x in requested if found(offered, x)]
    if fallback and "original" not in narrated and found(offered, "original"):
        narrated.append("original")
    where = ""
    if only_audio:
        # The language exists, but not in a format that can be saved.
        if any(
            found(offered if x not in narrated else formats, x, any_codec=True) for x in requested
        ):
            where = f" {IN_A_SUPPORTED_FORMAT}"
        tracks = [f for f in tracks if audio_file_format(f)]
    available: dict[str, str] = {}
    for track in tracks:
        language = _spoken_language(track)
        available.setdefault(
            normalize_language(language), _track_label(language) or "unknown language"
        )
    first = f"This video has no {' or '.join(map(_language_label, requested))} audio{where}. "
    if available:
        first += f"It has: {', '.join(available[code] for code in sorted(available))}."
    elif not _audio_tracks(formats):
        first += "The only audio of the video has a narrator, and it is ignored."
    elif len(formats) != len(offered):
        first += "None of its audio without a narrator can be saved without converting it."
    else:
        first += "None of its audio can be saved without converting it."
    lines = [first]
    with_narrator = " and ".join(map(_language_label, narrated))
    if with_narrator and _audio_tracks(formats):
        # There can be another track without a narrator that cannot be saved.
        unsaved = any(found(formats, x, any_codec=True) for x in narrated)
        kind = f"{with_narrator} audio" + (f" {IN_A_SUPPORTED_FORMAT}" if unsaved else "")
        lines.append(f"The only {kind} has a narrator, and it is ignored.")
    generic = dict.fromkeys(
        base
        for base, separator, _region in (normalize_language(x).partition("-") for x in requested)
        if separator and base in available
    )
    changes = []
    if generic:
        options = " or ".join(
            f'"{name if "any region" in name else name + " (any region)"}"'
            for name in (LANGUAGE_NAMES.get(base, base) for base in generic)
        )
        changes.append(f"• Choose {options} as the audio language.")
    if found(formats, "original"):
        changes.append(
            f'• In {ADVANCED_SETTINGS_LABEL}, set "{MISSING_AUDIO_LABEL}" to "{FALLBACK_LABEL}".'
        )
    if with_narrator:
        changes.append(
            f'• In {ADVANCED_SETTINGS_LABEL}, turn off "{IGNORE_NARRATOR_LABEL}" to use the '
            f"{with_narrator} audio with a narrator."
        )
    if changes:
        lines.append("To download it, do one of these:" if len(changes) > 1 else "To download it:")
    lines += changes
    return "\n".join(lines)


def select_audio(
    formats: list[dict[str, Any]],
    language: str,
    *,
    only_audio: bool = False,
    audio_quality: str = BEST_AUDIO,
) -> AudioChoice:
    """Select ONE audio-only format. No silent fallback for a specified language.

    Generic 'es' cannot establish Spain vs LatAm; reject it for the Spain-specific
    selection unless no region is requested. Missing language metadata is not proof.

    When only the audio is requested, it must fit in a file without converting it. The quality
    only decides between the tracks that satisfy the request.
    """
    tracks = _audio_tracks(formats)
    if not tracks:
        return AudioChoice(None, "?", NO_AUDIO_TRACKS, False)

    def eligible(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [f for f in candidates if not only_audio or audio_file_format(f)]

    def quality(track: dict[str, Any]) -> tuple[bool, bool, float, float]:
        return _audio_quality_key(track, audio_quality)

    unsupported = AudioChoice(None, "?", f"Not available {IN_A_SUPPORTED_FORMAT}", False)

    if language not in {"auto", "original"}:
        choices = [f for f in tracks if language_matches(_spoken_language(f), language)]
        if not choices:
            return AudioChoice(None, "?", "Requested audio language not identified", False)
        choices = eligible(choices)
        if not choices:
            return unsupported
        choices.sort(key=quality)
        selected = choices[-1]
        return AudioChoice(
            str(selected["format_id"]),
            str(selected.get("language")),
            "Language matched by metadata",
            True,
        )

    # Original: yt-dlp marks original tracks through their preference or format_note.
    # If that evidence is absent, use the extractor's default preference only.
    if language == "original":
        original = [f for f in tracks if _original_track(f)]
        if original:
            tracks = original
        else:
            defaults = [
                f
                for f in tracks
                if f.get("language_preference") is not None and f["language_preference"] >= 0
            ]
            if defaults:
                tracks = defaults
    # After the restriction above: another language never replaces an original in another codec.
    tracks = eligible(tracks)
    if not tracks:
        return unsupported
    tracks.sort(
        key=lambda f: (
            f["language_preference"] if f.get("language_preference") is not None else -1,
            *quality(f),
        )
    )
    selected = tracks[-1]
    return AudioChoice(
        str(selected["format_id"]),
        str(selected.get("language") or "unknown"),
        "Track marked as original by the extractor"
        if language == "original" and _original_track(selected)
        else "Extractor preference (unverified)",
        language == "original" and _original_track(selected),
    )


def output_template(index: int | None = None) -> str:
    """Return the yt-dlp name template, with the position in the playlist if given."""
    prefix = f"{index:03d} - " if index is not None else ""
    return prefix + "%(title).180B [%(id)s].%(ext)s"


def _acquisition_args(directory: Path, fmt: str, time_range: TimeRange | None) -> list[str]:
    return [
        "--no-playlist",
        *(["--download-sections", "*" + time_range.key] if time_range else []),
        "--newline",
        "--continue",
        "--no-overwrites",
        "--abort-on-error",
        # Otherwise, yt-dlp skips a part that it cannot get and leaves a gap.
        "--abort-on-unavailable-fragments",
        *FRAGMENT_RETRY_ARGS,
        "--windows-filenames",
        "-P",
        str(directory),
        "-o",
        "%(id)s.%(ext)s",
        "-f",
        fmt,
        "--progress-template",
        "download:YTSD_PROGRESS:%(progress._percent_str)s",
    ]


def audio_args(
    directory: Path, audio_id: str, info_file: Path, time_range: TimeRange | None
) -> list[str]:
    """Return the arguments to download exactly one audio format, as it is delivered."""
    return [
        *_acquisition_args(directory, audio_id, time_range),
        # The file is copied to its final container later.
        "--fixup",
        "never",
        "--load-info-json",
        str(info_file),
    ]


def download_args(
    url: str,
    directory: Path,
    video_id: str,
    audio_id: str,
    quality: str,
    index: int | None,
    *,
    info_file: Path | None = None,
    time_range: TimeRange | None = None,
    audio_ids: tuple[str, ...] | None = None,
    container: str = "mkv",
    copy_streams: bool = False,
) -> list[str]:
    """Explicit formats prevent accidentally choosing a different language."""
    if not video_id or not audio_id:
        raise ValueError("Independent video and audio tracks are required")
    selected_audio = audio_ids if audio_ids is not None else (audio_id,)
    if not selected_audio or any(not track for track in selected_audio):
        raise ValueError("At least one audio track is required")
    if container not in {"mp4", "mkv"}:
        raise ValueError("Unknown container")
    fmt = "+".join((video_id, *selected_audio))
    if quality not in QUALITY:
        raise ValueError("Unknown quality")
    return [
        *_acquisition_args(directory, fmt, time_range),
        "--keep-video",
        *(["--audio-multistreams"] if len(selected_audio) > 1 else []),
        "--merge-output-format",
        container,
        *([] if copy_streams else ["--recode-video", container]),
        *(["--load-info-json", str(info_file)] if info_file is not None else [url]),
    ]


def valid_language(value: object, *, audio: bool = False) -> bool:
    """Check a language code. Audio also accepts the original and auto options."""
    return isinstance(value, str) and (
        (audio and value in {"original", "auto"})
        or (
            value not in {"original", "auto", "live_chat"}
            and re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", value) is not None
        )
    )


@dataclass(frozen=True)
class TrackPlan:
    """Tracks to download for one video, and the requested ones that it lacks."""

    audios: tuple[AudioChoice, ...]
    subtitles: tuple[dict[str, Any], ...]
    missing_audio: tuple[str, ...]
    missing_subtitles: tuple[str, ...]
    default_index: int
    container: str
    fallback: bool


def _usable_subtitles(metadata: dict[str, Any], source: str) -> dict[str, list[dict[str, Any]]]:
    """Return the formats of each language that can be converted, without the live chat."""
    usable = {
        language: [f for f in formats if f.get("url") and f.get("ext") in SUBTITLE_FORMATS]
        for language, formats in (metadata.get(source) or {}).items()
        if valid_language(language)
    }
    return {language: formats for language, formats in usable.items() if formats}


def resolve_subtitles(
    metadata: dict[str, Any], prefs: Preferences
) -> tuple[tuple[dict[str, Any], ...], tuple[str, ...]]:
    """Return the selected subtitles of a video, and the requested languages that it lacks.

    Each subtitle has the requests that it satisfies.
    """
    subtitles: list[dict[str, Any]] = []
    absent: list[str] = []
    for requested in prefs.subtitle_languages:
        selected = None
        for source in (
            ("subtitles", "automatic_captions") if prefs.automatic_subtitles else ("subtitles",)
        ):
            candidates = _usable_subtitles(metadata, source)
            keys = sorted(k for k in candidates if language_matches(k, requested))
            keys.sort(key=lambda k: normalize_language(k) != normalize_language(requested))
            if keys:
                selected = {
                    "language": keys[0],
                    "source": source,
                    "formats": candidates[keys[0]],
                    "requests": [requested],
                }
                break
        if not selected:
            absent.append(requested)
            continue
        same = next((s for s in subtitles if s["language"] == selected["language"]), None)
        if same:
            same["requests"].append(requested)
        else:
            subtitles.append(selected)
    return tuple(subtitles), tuple(absent)


def missing_subtitles_reason(metadata: dict[str, Any], prefs: Preferences) -> str:
    """Explain why no requested subtitle could be selected, and what the video has."""
    published = sorted(_usable_subtitles(metadata, "subtitles"), key=normalize_language)
    requested = " or ".join(map(_language_label, prefs.subtitle_languages))
    reason = f"This video has no {requested} subtitles. " + (
        f"Its published subtitles are: {', '.join(map(_track_label, published))}."
        if published
        else "It has no published subtitles."
    )
    if (
        not prefs.automatic_subtitles
        and resolve_subtitles(metadata, replace(prefs, automatic_subtitles=True))[0]
    ):
        reason += (
            "\nIt has automatic subtitles in a selected language. To save them, select "
            f'"{AUTOMATIC_SUBTITLES_LABEL}".'
        )
    return reason


def resolve_tracks(metadata: dict[str, Any], prefs: Preferences) -> TrackPlan:
    """Match the requested languages with the tracks that the video offers."""
    audios: list[AudioChoice] = []
    indices: dict[str, int] = {}
    missing: list[str] = []
    formats = accepted_formats(metadata.get("formats") or [], prefs)
    for language in prefs.requested_audio:
        choice = select_audio(formats, language, audio_quality=prefs.video_audio_quality)
        if not choice.format_id:
            missing.append(language)
            continue
        existing = next((i for i, a in enumerate(audios) if a.format_id == choice.format_id), None)
        indices[language] = len(audios) if existing is None else existing
        if existing is None:
            audios.append(choice)
    fallback = not audios and prefs.missing == "fallback"
    if fallback:
        choice = select_audio(formats, "original", audio_quality=prefs.video_audio_quality)
        if choice.format_id:
            audios.append(choice)
    subtitles, missing_subtitles = resolve_subtitles(metadata, prefs)
    return TrackPlan(
        tuple(audios),
        subtitles,
        tuple(missing),
        missing_subtitles,
        indices.get(prefs.default_audio or prefs.requested_audio[0], 0),
        prefs.container,
        fallback,
    )


@dataclass(frozen=True)
class AudioFile:
    """Track to save as a file, and the requested languages that it satisfies."""

    requests: tuple[str, ...]
    choice: AudioChoice
    track: dict[str, Any]
    ending: str = ""  # Only if a better track has the same language label and format.

    @property
    def language(self) -> str:
        """Return the language label of the track, or an empty text if it has none."""
        return str(self.track.get("language") or "")

    @property
    def extension(self) -> str:
        """Return the extension of the file, which depends on the codec."""
        return audio_file_format(self.track) or ""


def _name_ending(formats: list[dict[str, Any]], track: dict[str, Any], audio_quality: str) -> str:
    """Return what the name of an audio file needs to differ from the one of a better track.

    It depends on the tracks of the video and not on the requests, so a track always has the
    same name. The quality does not change it either: if Automatic gives a track that Original
    does not give, that track has no original marker, so Original never gives it.
    """

    def name(candidate: dict[str, Any]) -> tuple[str, str | None]:
        return normalize_language(candidate.get("language")), audio_file_format(candidate)

    same_name = [f for f in _audio_tracks(formats) if name(f) == name(track)]
    same_name.sort(key=lambda f: _audio_quality_key(f, audio_quality))
    if same_name[-1]["format_id"] == track["format_id"]:
        return ""
    original = select_audio(formats, "original", only_audio=True, audio_quality=audio_quality)
    return ORIGINAL_ENDING if original.format_id == track["format_id"] else AUTOMATIC_ENDING


def resolve_audio_files(
    formats: list[dict[str, Any]],
    requested: tuple[str, ...],
    audio_quality: str,
    offered: list[dict[str, Any]] | None = None,
) -> tuple[tuple[AudioFile, ...], dict[str, str]]:
    """Return one file for each different track, and why the other requests have none.

    The offered formats also have the ignored narrator tracks, which only explain an absence.
    """
    files: dict[str, AudioFile] = {}
    missing: dict[str, str] = {}
    for request in requested:
        choice = select_audio(formats, request, only_audio=True, audio_quality=audio_quality)
        if not choice.format_id:
            missing[request] = missing_language_reason(
                formats if offered is None else offered, request, only_audio=True
            )
            continue
        track = next(f for f in formats if f.get("format_id") == choice.format_id)
        known = files.get(choice.format_id)
        files[choice.format_id] = (
            replace(known, requests=(*known.requests, request))
            if known
            else AudioFile((request,), choice, track, _name_ending(formats, track, audio_quality))
        )
    return tuple(files.values()), missing


def same_audio_with_any_quality(formats: list[dict[str, Any]], request: str) -> bool:
    """Tell whether every quality gives the same track when only the audio is requested."""
    tracks = {
        select_audio(formats, request, only_audio=True, audio_quality=quality).format_id
        for quality in AUDIO_QUALITIES
    }
    return len(tracks) == 1 and None not in tracks


def valid_impersonation(value: object) -> bool:
    """Check the format of an impersonation profile, not whether yt-dlp supports it."""
    return (
        isinstance(value, str)
        and len(value) <= 80
        and (value == "auto" or re.fullmatch(r"[a-z][a-z0-9-]*(?::[a-z0-9-]+)?", value) is not None)
    )


# yt-dlp reports these when its JavaScript challenge solver cannot handle the current
# YouTube player. The final error is then a generic "not available"/"no formats" message.
_PLAYER_CHALLENGE_FAILURE = re.compile(
    r"challenge solving failed|\[jsc\][^\n]*\berror\b|(?:nsig|signature) extraction failed",
    re.IGNORECASE,
)

PLAYER_CHALLENGE_HINT = (
    "yt-dlp could not solve YouTube's player challenge, so no downloadable formats were "
    "found. This usually means the installed yt-dlp is older than YouTube's current player, "
    "not that the video is unavailable. Use 'Update tools' and retry; if no update is "
    "offered, open Tools and use 'Try latest'."
)


def player_challenge_failed(line: str) -> bool:
    """True when a yt-dlp output line reports a failed YouTube player challenge."""
    return line.startswith("WARNING:") and _PLAYER_CHALLENGE_FAILURE.search(line) is not None
