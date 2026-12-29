"""Downloads of only the audio, with simulated requests and without real waits."""

import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from itertools import permutations, product
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import (
    AUDIO,
    BEST_AUDIO,
    COMPATIBLE_AUDIO,
    FALLBACK_LABEL,
    NO_AUDIO_TRACKS,
    SUBTITLES,
    Preferences,
    audio_file_format,
    missing_audio_reason,
    resolve_audio_files,
    resolve_tracks,
    select_audio,
)
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.languages import container_language
from youtube_smart_downloader.media_parts import PartLost
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import (
    archive_languages,
    archive_video,
    archived_languages,
    publish_file,
)

IDS = ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")
LINKS = [f"https://www.youtube.com/watch?v={video_id}" for video_id in IDS]
STEM = f"Sample [{IDS[0]}]"
TOO_MANY = "ERROR: HTTP Error 429: Too Many Requests"
FORBIDDEN = "ERROR: HTTP Error 403: Forbidden"
PREFS = Preferences(
    content=AUDIO, audio_languages=("es", "en"), playlist_subfolder=False, video_pause_seconds=0
)
BEST = replace(PREFS, audio_quality=BEST_AUDIO)


def track(name: str, language: str | None, codec: str = "mp4a.40.2", **values: Any) -> Any:
    extension = "webm" if codec == "opus" else "m4a"
    return {
        "format_id": name,
        "language": language,
        "acodec": codec,
        "vcodec": "none",
        "ext": extension,
        "abr": 128,
        **values,
    }


class Job:
    """An engine whose requests are simulated and whose waits are only recorded."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.status = Mock()
        self.progress = Mock()
        self.engine = DownloadEngine(self.status, self.progress)
        self.waits: list[int] = []
        self.inspected: list[str] = []
        self.requested: list[str] = []
        self.errors: dict[str, list[str]] = {}
        self.before_request: Callable[[str], None] = lambda name: None
        self.probed: dict[str, Any] = {}
        self.metadata: dict[str, Any] = {
            "title": "Sample",
            "duration": 10,
            "formats": [track("es", "es"), track("en", "en")],
        }
        monkeypatch.setattr(self.engine, "missing_tools", lambda: [])
        monkeypatch.setattr(self.engine.cancel_event, "wait", self.wait)
        monkeypatch.setattr(self.engine.runner, "run", self.run)

    def wait(self, seconds: float) -> bool:
        self.waits.append(int(seconds))
        return False

    def run(
        self, command: list[str], *, on_line: Callable[[str], None] | None = None, **_kwargs: Any
    ) -> str:
        self.engine.runner.check_cancelled()
        program = Path(command[0]).stem
        if program == "ffmpeg":
            # The simulated file is what ffprobe would say about it.
            extension = command[-1].rpartition(".")[2]
            language = command[command.index("-metadata:s:a:0") + 1].partition("=")[2]
            length = float(command[command.index("-t") + 1]) if "-t" in command else 10
            stream = {
                "codec_type": "audio",
                "codec_name": "aac" if extension == "m4a" else "opus",
                "tags": {"language": language},
            }
            container = "mov,mp4,m4a" if extension == "m4a" else "ogg"
            data = {
                "streams": [stream],
                "format": {"format_name": container, "duration": length},
            }
            Path(command[-1]).write_text(json.dumps(data), encoding="utf-8")
            return ""
        if program == "ffprobe":
            data = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
            return json.dumps({**data, **self.probed})
        if "--dump-single-json" in command:
            # The check of the formats would request a part of the video.
            assert "--no-check-formats" in command
            self.inspected.append(command[-1])
            return json.dumps({"id": command[-1][-11:], **self.metadata})
        name = command[command.index("-f") + 1]
        self.before_request(name)
        self.requested.append(name)
        assert on_line
        on_line("YTSD_PROGRESS: 50.0%")
        if self.errors.get(name):
            error = self.errors[name].pop(0)
            on_line(error)
            raise RuntimeError(f"yt-dlp failed: {error}")
        info = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        assert [x["format_id"] for x in info["formats"]] == [name]
        folder = Path(command[command.index("-P") + 1])
        (folder / f"{info['id']}.{info['formats'][0]['ext']}").write_text("media")
        return ""

    def messages(self) -> str:
        return "\n".join(str(call.args[0]) for call in self.status.call_args_list)

    def download(self, folder: Path, prefs: Preferences = PREFS, source: Any = LINKS[0]) -> Any:
        self.inspected.clear()
        self.requested.clear()
        return self.engine.download(source, folder, False, prefs)


@pytest.fixture
def job(monkeypatch: pytest.MonkeyPatch) -> Job:
    return Job(monkeypatch)


def results(report: Any, item: int = 0) -> dict[str, str]:
    return {
        request: x["status"]
        for x in report["items"][item]["audio_files"]
        for request in x["requested"]
    }


def files(folder: Path) -> set[str]:
    return {path.name for path in folder.iterdir() if path.suffix in {".m4a", ".opus"}}


def archive(folder: Path) -> list[str]:
    path = folder / ".ytsd-audio.txt"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


# Selection


@pytest.mark.parametrize(
    "codec,expected",
    [
        ("mp4a.40.2", "m4a"),
        ("mp4a.40.5", "m4a"),
        ("mp4a", "m4a"),
        ("aac", "m4a"),
        ("opus", "opus"),
        ("ec-3", None),
        ("mp4a.a6", None),
        ("mp4a.6B", None),
        ("vorbis", None),
        ("unknown", None),
        (None, None),
    ],
)
def test_only_aac_and_opus_have_a_file(codec: str | None, expected: str | None) -> None:
    assert audio_file_format({"acodec": codec}) == expected


def chosen(
    formats: list[Any],
    language: str,
    *,
    only_audio: bool = True,
    audio_quality: str = COMPATIBLE_AUDIO,
) -> str | None:
    return select_audio(
        formats, language, only_audio=only_audio, audio_quality=audio_quality
    ).format_id


@pytest.mark.parametrize("language", ["es", "auto", "original"])
def test_quality_decides_between_aac_and_a_higher_bitrate(language: str) -> None:
    formats = [
        track("low", "es", abr=48),
        track("aac", "es", abr=128),
        track("opus-low", "es", "opus", abr=60),
        track("opus", "es", "opus", abr=160),
        track("surround", "es", "ec-3", abr=384),
    ]
    assert chosen(formats, language) == "aac"
    assert chosen(formats, language, audio_quality=BEST_AUDIO) == "opus"
    assert chosen(formats[:3], language, audio_quality=BEST_AUDIO) == "aac"
    # A video admits any codec, and a language without AAC is not missing.
    assert chosen(formats, language, only_audio=False) == "aac"
    assert chosen(formats, language, only_audio=False, audio_quality=BEST_AUDIO) == "surround"
    assert chosen(formats[2:], language, only_audio=False) == "surround"
    assert chosen(formats[2:], language) == "opus"
    assert chosen(formats[4:], language) is None


def test_codec_goes_after_the_language_the_marker_and_the_preference() -> None:
    formats = [
        track("es", "es", "opus", format_note="original", language_preference=10),
        track("en", "en", language_preference=-1),
    ]
    for language in ("es", "original", "auto"):
        assert chosen(formats, language) == "es"
        assert chosen(formats, language, only_audio=False) == "es"
    # Neither does a higher bitrate.
    formats[1]["abr"] = 256
    for language in ("es", "original", "auto"):
        assert chosen(formats, language, audio_quality=BEST_AUDIO) == "es"


def test_same_bitrate() -> None:
    formats = [track("opus", "es", "opus", tbr=130), track("aac", "es", tbr=129)]
    assert chosen(formats, "es") == "aac"
    assert chosen(formats, "es", audio_quality=BEST_AUDIO) == "opus"


@pytest.mark.parametrize("only_audio", [True, False])
@pytest.mark.parametrize("quality", [COMPATIBLE_AUDIO, BEST_AUDIO])
@pytest.mark.parametrize("language", ["es", "auto", "original"])
def test_compressed_dynamic_range_is_only_the_last_option(
    language: str, quality: str, only_audio: bool
) -> None:
    def select(*formats: Any) -> str | None:
        return chosen(list(formats), language, only_audio=only_audio, audio_quality=quality)

    normal = track("140", "es", abr=128)
    drc = track("140-drc", "es", abr=130)
    assert select(normal, drc) == select(drc, normal) == "140"
    # Before the preferred codec.
    opus = track("251", "es", "opus", abr=100)
    assert select(opus, drc) == select(drc, opus) == "251"
    # If all of them have it, the quality decides.
    assert select(drc) == "140-drc"
    opus_drc = track("251-drc", "es", "opus", abr=141)
    expected = "140-drc" if quality == COMPATIBLE_AUDIO else "251-drc"
    assert select(drc, opus_drc) == select(opus_drc, drc) == expected
    # A normal track in a format without a file is not an option for only the audio.
    surround = track("380", "es", "ec-3", abr=384)
    assert select(surround, drc) == ("140-drc" if only_audio else "380")


@pytest.mark.parametrize("only_audio", [True, False])
@pytest.mark.parametrize("quality", [COMPATIBLE_AUDIO, BEST_AUDIO])
def test_dynamic_range_goes_after_the_language_the_marker_and_the_preference(
    quality: str, only_audio: bool
) -> None:
    def select(formats: list[Any], language: str) -> str | None:
        return chosen(formats, language, only_audio=only_audio, audio_quality=quality)

    drc = track("140-drc", "es", language_preference=10)
    formats = [drc, track("en", "en", abr=256, language_preference=-1)]
    for language in ("es", "original", "auto"):
        assert select(formats, language) == "140-drc"
    # Neither does another track of the same language replace the only original one.
    formats = [drc, track("140", "es", abr=256, language_preference=5)]
    assert select(formats, "original") == select(formats, "auto") == "140-drc"
    assert select(formats, "es") == "140"
    original = select_audio(formats, "original", only_audio=only_audio, audio_quality=quality)
    assert original.verified


def test_dynamic_range_of_the_audio_of_a_video() -> None:
    formats = [track("140", "es"), track("140-drc", "es", abr=130), track("en-drc", "en")]
    plan = resolve_tracks({"formats": formats}, Preferences(audio_languages=("es", "en")))
    assert [x.format_id for x in plan.audios] == ["140", "en-drc"]
    assert not plan.missing_audio


@pytest.mark.parametrize(
    "values,marked",
    [
        ({"format_id": "251-drc"}, True),
        ({"format_id": "251-drc-1"}, True),
        ({"format_id": "251-DRC"}, True),
        ({"format_note": "DRC"}, True),
        ({"format_note": "Spanish original (default), medium, DRC"}, True),
        ({"format_note": "medium,drc , low"}, True),
        ({"format_id": "251-drcx"}, False),
        ({"format_id": "xdrc-1"}, False),
        ({"format_id": "251_drc"}, False),
        ({"format_note": "medium, DRCX"}, False),
        ({"format_note": "no DRC"}, False),
        ({"format_note": None}, False),
        ({}, False),
    ],
)
def test_marks_of_a_compressed_dynamic_range(values: Any, marked: bool) -> None:
    candidate = {**track("251", "es", "opus", abr=141), **values}
    selected = chosen([track("normal", "es", "opus"), candidate], "es")
    assert selected == ("normal" if marked else candidate["format_id"])


def test_default_qualities_are_the_ones_before_the_choice() -> None:
    assert Preferences().audio_quality == COMPATIBLE_AUDIO
    assert Preferences().video_audio_quality == BEST_AUDIO
    for prefs in (Preferences(audio_quality="opus"), Preferences(video_audio_quality="aac")):
        with pytest.raises(ValueError, match="Unknown audio quality"):
            prefs.validate()


@pytest.mark.parametrize("only_audio_quality", [COMPATIBLE_AUDIO, BEST_AUDIO])
def test_quality_of_the_audio_of_a_video(only_audio_quality: str) -> None:
    formats = [
        track("es-aac", "es"),
        track("es-opus", "es", "opus", abr=160),
        track("fr-opus", "fr", "opus", format_note="original"),
        track("de", "de"),
    ]
    # The one of only the audio has no effect here.
    prefs = Preferences(audio_languages=("es", "fr"), audio_quality=only_audio_quality)
    plan = resolve_tracks({"formats": formats}, prefs)
    assert [x.format_id for x in plan.audios] == ["es-opus", "fr-opus"]
    prefs = replace(prefs, video_audio_quality=COMPATIBLE_AUDIO)
    plan = resolve_tracks({"formats": formats}, prefs)
    assert [x.format_id for x in plan.audios] == ["es-aac", "fr-opus"]
    assert not plan.missing_audio
    fallback = replace(prefs, audio_languages=("it",), missing="fallback")
    assert resolve_tracks({"formats": formats}, fallback).audios[0].format_id == "fr-opus"


@pytest.mark.parametrize("values", [{"format_note": "original"}, {"language_preference": 10}])
def test_another_language_never_replaces_an_original_in_another_codec(values: Any) -> None:
    formats = [track("es", "es", "ec-3", **values), track("en", "en", language_preference=-1)]
    assert chosen(formats, "original") is None


def test_reason_of_a_missing_language() -> None:
    formats = [track("es", "es", "ec-3"), track("en", "en")]
    reason = missing_audio_reason(formats, ("es",), only_audio=True)
    assert "no Spanish (any region) audio in a supported format (AAC or Opus)" in reason
    assert "It has: English (no region)." in reason and FALLBACK_LABEL in reason
    reason = missing_audio_reason(formats[:1], ("es",), only_audio=True)
    assert "supported format" in reason and FALLBACK_LABEL not in reason
    # The original audio cannot be saved, but the generic language can.
    formats = [track("fr", "fr", "ec-3", format_note="original"), track("es", "es")]
    reason = missing_audio_reason(formats, ("es-ES",), only_audio=True)
    assert '"Spanish (any region)" as the audio language' in reason
    assert FALLBACK_LABEL not in reason
    # An ordinary absence has the same explanation as in a video.
    assert missing_audio_reason(formats[1:], ("fr",), only_audio=True) == missing_audio_reason(
        formats[1:], ("fr",)
    )


# Files


def test_each_language_is_a_file_without_the_video(job: Job, tmp_path: Path) -> None:
    # The video would be omitted: it has no independent video stream.
    report = job.download(tmp_path)
    assert files(tmp_path) == {f"{STEM}.es.m4a", f"{STEM}.en.m4a"}
    assert job.requested == ["es", "en"]
    assert report["state"] == "completed" and report["content"] == "audio"
    assert report["downloaded"] == ["Sample: es (AAC), en (AAC)"] and not report["incomplete"]
    (saved, _other) = report["items"][0]["audio_files"]
    assert saved == {
        "requested": ["es"],
        "language": "es",
        "ending": "",
        "verified": True,
        "evidence": "Language matched by metadata",
        "status": "saved",
        "codec": "mp4a.40.2",
        "codec_name": "AAC",
        "bitrate_kbps": 128,
        "output": str(tmp_path / f"{STEM}.es.m4a"),
    }
    assert archive(tmp_path) == [f"youtube {IDS[0]} en", f"youtube {IDS[0]} es"]
    assert not (tmp_path / ".ytsd-video.txt").exists()
    assert not list(tmp_path.glob(".ytsd-work/*"))
    assert json.loads(Path(report["report_path"]).read_text(encoding="utf-8")) == report


def test_name_has_the_label_the_position_and_the_range(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [track("es", "es-419", "opus")]
    prefs = replace(PREFS, audio_languages=("es",))
    job.download(tmp_path, prefs, [DownloadRequest(LINKS[0], TimeRange(1, 4))])
    assert files(tmp_path) == {f"001 - Sample [1-4s] [{IDS[0]}].es-419.opus"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} 1-4 es"]


def test_unknown_language_is_not_in_the_name(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [track("x", None)]
    report = job.download(tmp_path, replace(PREFS, audio_languages=("auto",)))
    assert files(tmp_path) == {f"{STEM}.m4a"}
    result = report["items"][0]["audio_files"][0]
    assert result["language"] == "unknown" and not result["verified"]
    assert "Audio: unknown" in job.messages()


def test_requests_with_the_same_track_give_one_file(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [
        track("low", "es-419", abr=64),
        track("aac", "es-419", format_note="original"),
    ]
    prefs = replace(PREFS, audio_languages=("original", "es", "es-419"))
    report = job.download(tmp_path, prefs)
    assert job.requested == ["aac"] and files(tmp_path) == {f"{STEM}.es-419.m4a"}
    assert set(results(report).values()) == {"saved"} and len(archive(tmp_path)) == 3
    assert job.download(tmp_path, prefs)["archived"] == ["Sample"] and not job.requested


# Several tracks with the same language and format


def three_tracks(language: str | None = "es", codec: str = "mp4a.40.2") -> list[Any]:
    """Offer one track for Spanish, another one for Original and another one for Automatic."""
    return [
        track("auto", language, codec, abr=96, language_preference=20),
        track("best", language, codec, abr=192),
        track("original", language, codec, abr=128, language_preference=10),
    ]


NAMES = {"es": "es.m4a", "original": "es.original.m4a", "auto": "es.automatic.m4a"}


@pytest.mark.parametrize("quality", [COMPATIBLE_AUDIO, BEST_AUDIO])
@pytest.mark.parametrize(
    "requests", [x for size in (1, 2, 3) for x in permutations(("es", "original", "auto"), size)]
)
def test_each_different_track_has_its_file_in_any_order(
    job: Job, tmp_path: Path, requests: tuple[str, ...], quality: str
) -> None:
    job.metadata["formats"] = three_tracks()
    prefs = replace(PREFS, audio_languages=requests, audio_quality=quality)
    report = job.download(tmp_path, prefs)
    tracks = {"es": "best"}
    assert job.requested == [tracks.get(x, x) for x in requests]
    saved = {x["requested"][0]: x["output"] for x in report["items"][0]["audio_files"]}
    assert saved == {x: str(tmp_path / f"{STEM}.{NAMES[x]}") for x in requests}
    assert files(tmp_path) == {f"{STEM}.{NAMES[x]}" for x in requests}
    assert set(results(report)) == set(requests) and len(archive(tmp_path)) == len(requests)
    assert job.download(tmp_path, prefs)["archived"] and not job.requested


def test_names_do_not_depend_on_the_session(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks()
    for request in ("original", "auto", "es"):
        report = job.download(tmp_path, replace(PREFS, audio_languages=(request,)))
        assert report["downloaded"] and len(job.requested) == 1
    assert files(tmp_path) == {f"{STEM}.{name}" for name in NAMES.values()}


def test_log_and_report_identify_each_file(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks()
    prefs = replace(PREFS, audio_languages=("es", "original"))
    report = job.download(tmp_path, prefs)
    assert report["downloaded"] == ["Sample: es (AAC), es original (AAC)"]
    assert [x["ending"] for x in report["items"][0]["audio_files"]] == ["", "original"]
    assert [x["verified"] for x in report["items"][0]["audio_files"]] == [True, True]
    assert "Audio: es (AAC, 192 kbps)" in job.messages()
    assert "Audio: es original (AAC, 128 kbps)" in job.messages()


def test_original_and_automatic_with_the_same_track(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks()[1:]
    report = job.download(tmp_path, replace(PREFS, audio_languages=("auto",)))
    assert report["downloaded"] and files(tmp_path) == {f"{STEM}.es.original.m4a"}
    folder = tmp_path / "both"
    report = job.download(folder, replace(PREFS, audio_languages=("auto", "original")))
    assert job.requested == ["original"] and files(folder) == {f"{STEM}.es.original.m4a"}
    assert results(report) == {"auto": "saved", "original": "saved"}
    assert archive(folder) == [f"youtube {IDS[0]} auto", f"youtube {IDS[0]} original"]


def test_different_formats_have_no_ending(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [
        track("aac", "es", format_note="original"),
        track("opus", "es", "opus", abr=160),
    ]
    prefs = replace(BEST, audio_languages=("es", "original"))
    report = job.download(tmp_path, prefs)
    assert job.requested == ["opus", "aac"]
    assert files(tmp_path) == {f"{STEM}.es.opus", f"{STEM}.es.m4a"}
    assert report["downloaded"] == ["Sample: es (Opus), es (AAC)"]


def test_ending_without_a_language(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks(None)
    report = job.download(tmp_path, replace(PREFS, audio_languages=("original", "auto")))
    assert files(tmp_path) == {f"{STEM}.original.m4a", f"{STEM}.automatic.m4a"}
    assert report["downloaded"] == ["Sample: unknown original (AAC), unknown automatic (AAC)"]


def test_fallback_has_the_ending(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks()
    prefs = replace(PREFS, audio_languages=("fr",), missing="fallback")
    assert job.download(tmp_path, prefs)["items"][0]["fallback"]
    assert files(tmp_path) == {f"{STEM}.es.original.m4a"}


@pytest.mark.parametrize(
    "first,second,ending",
    [
        # The last one is the best one if they are equal.
        ({}, {}, "original"),
        ({"abr": None}, {"abr": None}, "original"),
        ({"tbr": 130}, {"tbr": 129}, ""),
        ({"abr": None, "tbr": 130}, {"abr": None}, ""),
        ({"abr": None}, {"abr": 1}, "original"),
        ({"abr": 1}, {"abr": None}, ""),
    ],
)
def test_equal_and_unknown_bitrates(first: Any, second: Any, ending: str) -> None:
    formats = [track("a", "es", language_preference=10, **first), track("b", "es", **second)]
    for quality in (COMPATIBLE_AUDIO, BEST_AUDIO):
        (file,) = resolve_audio_files(formats, ("original",), quality)[0]
        assert (file.choice.format_id, file.ending) == ("a", ending)
        assert chosen(formats, "es", audio_quality=quality) == ("b" if ending else "a")


@pytest.mark.parametrize("quality", [COMPATIBLE_AUDIO, BEST_AUDIO])
@pytest.mark.parametrize(
    "requests", [x for size in (1, 2) for x in permutations(("es", "original"), size)]
)
def test_name_without_ending_is_of_the_track_without_compressed_dynamic_range(
    job: Job, tmp_path: Path, requests: tuple[str, ...], quality: str
) -> None:
    job.metadata["formats"] = [
        track("140", "es", abr=128),
        track("140-drc", "es", abr=130, language_preference=10),
    ]
    prefs = replace(PREFS, audio_quality=quality)
    # In one session, and then in several.
    for folder, sessions in (("one", [requests]), ("several", [(x,) for x in requests])):
        for session in sessions:
            job.download(tmp_path / folder, replace(prefs, audio_languages=session))
        assert files(tmp_path / folder) == {f"{STEM}.{NAMES[x]}" for x in requests}


def test_existing_file_with_an_ending_is_kept(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = three_tracks()
    existing = tmp_path / f"{STEM}.es.original.m4a"
    existing.write_text("user file")
    report = job.download(tmp_path, replace(PREFS, audio_languages=("original", "es")))
    assert results(report) == {"original": "existing", "es": "saved"}
    assert existing.read_text() == "user file"
    assert files(tmp_path) == {existing.name, f"{STEM}.es.m4a"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es"]
    assert f"Already in the folder, not changed: {existing.name}" in job.messages()


@pytest.mark.parametrize("failed,request_failed", [("best", "es"), ("original", "original")])
def test_failure_of_one_of_two_tracks_with_the_same_language(
    job: Job, tmp_path: Path, failed: str, request_failed: str
) -> None:
    job.metadata["formats"] = three_tracks()
    prefs = replace(PREFS, audio_languages=("es", "original"))
    job.errors[failed] = [FORBIDDEN]
    report = job.download(tmp_path, prefs)
    (saved,) = {"es", "original"} - {request_failed}
    assert results(report) == {request_failed: "failed", saved: "saved"}
    name = "es original (AAC)" if failed == "original" else "es (AAC)"
    assert report["incomplete"][0].startswith(f"Sample: {name}: yt-dlp failed")
    assert f"{name} not saved" in job.messages()
    assert archive(tmp_path) == [f"youtube {IDS[0]} {saved}"]
    assert job.download(tmp_path, prefs)["downloaded"] and job.requested == [failed]
    assert files(tmp_path) == {f"{STEM}.es.m4a", f"{STEM}.es.original.m4a"}


def test_one_recording_offered_in_several_ways_gives_one_file(job: Job, tmp_path: Path) -> None:
    # Only one of them has the text of the marker, as yt-dlp does with DASH and HLS.
    job.metadata["formats"] = [
        track("dash", "es", language_preference=10, format_note="medium (original)"),
        track("direct", "es", language_preference=10, abr=130),
        track("opus", "es", "opus", language_preference=10, abr=160),
        track("en", "en", language_preference=-1, abr=256),
    ]
    prefs = replace(PREFS, audio_languages=("es", "original", "auto"))
    for quality, selected in ((COMPATIBLE_AUDIO, "direct"), (BEST_AUDIO, "opus")):
        report = job.download(tmp_path, replace(prefs, audio_quality=quality))
        assert job.requested == [selected]
        assert results(report) == dict.fromkeys(prefs.requested_audio, "saved")
    assert files(tmp_path) == {f"{STEM}.es.m4a", f"{STEM}.es.opus"}


def test_a_track_has_one_name_with_any_quality_and_request() -> None:
    # Every combination of what decides the name, for three tracks.
    kinds = [
        track("", "es", codec, abr=abr, language_preference=preference, format_note=note)
        for codec in ("mp4a.40.2", "opus")
        for abr in (64, 128)
        for preference in (-1, 5, 10, 20)
        for note in ("", "DRC")
    ]
    for offered in product(kinds, repeat=3):
        formats = [{**x, "format_id": str(i)} for i, x in enumerate(offered)]
        names: dict[str | None, set[tuple[str, str]]] = {}
        for quality in (COMPATIBLE_AUDIO, BEST_AUDIO):
            for request in ("es", "original", "auto"):
                (file,) = resolve_audio_files(formats, (request,), quality)[0]
                names.setdefault(file.choice.format_id, set()).add((file.ending, file.extension))
        assert all(len(x) == 1 for x in names.values()), formats
        assert len({name for x in names.values() for name in x}) == len(names), formats


def test_missing_language_is_reported_and_the_others_are_saved(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"].append(track("de", "de", "ec-3"))
    prefs = replace(PREFS, audio_languages=("fr", "de", "es"), missing="fallback")
    report = job.download(tmp_path, prefs)
    assert results(report) == {"es": "saved", "fr": "unavailable", "de": "unavailable"}
    assert report["items"][0]["missing_audio"] == ["fr", "de"]
    assert "de (Not available in a supported format (AAC or Opus))" in job.messages()
    assert report["downloaded"] and not report["incomplete"]
    assert archive(tmp_path) == [f"youtube {IDS[0]} es"]


def test_video_without_the_languages_is_skipped_with_the_reason(job: Job, tmp_path: Path) -> None:
    report = job.download(tmp_path, replace(PREFS, audio_languages=("fr",)))
    assert "has no French audio. It has: English" in report["omitted"][0]
    assert not job.requested and not archive(tmp_path)
    job.metadata["formats"] = [{"format_id": "18", "vcodec": "avc1", "acodec": "mp4a"}]
    report = job.download(tmp_path, replace(PREFS, missing="fallback"))
    assert report["omitted"] == [f"Sample: {NO_AUDIO_TRACKS}"]


def test_fallback_is_archived_as_original(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"][1]["format_note"] = "original"
    prefs = replace(PREFS, audio_languages=("fr",), missing="fallback")
    report = job.download(tmp_path, prefs, LINKS[:1])
    item = report["items"][0]
    assert item["fallback"] and item["missing_audio"] == ["fr"]
    assert not item["audio_files"][0]["verified"]
    assert files(tmp_path) == {f"001 - {STEM}.en.m4a"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} original"]

    report = job.download(tmp_path, prefs, LINKS[:1])
    assert job.inspected and not job.requested and report["archived"] == ["Sample"]

    # The missing language appears.
    job.metadata["formats"].append(track("fr", "fr"))
    assert job.download(tmp_path, prefs, LINKS[:1])["downloaded"] and job.requested == ["fr"]


def test_active_live_stream_fails(job: Job, tmp_path: Path) -> None:
    job.metadata["is_live"] = True
    report = job.download(tmp_path)
    assert "live stream" in report["failed"][0] and not job.requested


# Archive and existing files


def test_archives_of_the_video_and_of_the_audio_are_independent(job: Job, tmp_path: Path) -> None:
    archive_video(tmp_path, IDS[0])
    archive_video(tmp_path, IDS[0], TimeRange(0, 4))
    recorded = {path: path.read_bytes() for path in tmp_path.glob(".ytsd-*.txt")}
    source = [DownloadRequest(LINKS[0]), DownloadRequest(LINKS[0], TimeRange(0, 4))]
    report = job.download(tmp_path, PREFS, source)
    assert len(report["downloaded"]) == 2 and len(archive(tmp_path)) == 4
    assert all(path.read_bytes() == data for path, data in recorded.items())


def test_archived_entry_of_a_list_is_not_requested(job: Job, tmp_path: Path) -> None:
    archive_languages(tmp_path, AUDIO, IDS[0], None, ("es", "en"))
    archive_languages(tmp_path, AUDIO, IDS[1], None, ("es",))
    archive_languages(tmp_path, AUDIO, IDS[2], TimeRange(1, 2), ("es", "en"))
    report = job.download(tmp_path, replace(PREFS, video_pause_seconds=5), LINKS)
    # The first one has neither a request nor a pause.
    assert job.inspected == LINKS[1:] and job.waits == [5]
    assert job.requested == ["en", "es", "en"]
    assert results(report) == {"es": "archived", "en": "archived"}
    assert results(report, 1) == {"es": "archived", "en": "saved"}
    assert len(report["archived"]) == 1 and len(report["downloaded"]) == 2


def test_individual_video_already_archived(job: Job, tmp_path: Path) -> None:
    job.download(tmp_path)
    for name in files(tmp_path):
        (tmp_path / name).unlink()
    report = job.download(tmp_path)
    assert report["archived"] == ["Sample"] and not job.requested and not files(tmp_path)
    assert archived_languages(tmp_path, AUDIO, IDS[0], TimeRange(1), ("es", "en")) == ()


def test_archived_language_that_the_video_lost_is_not_missing(job: Job, tmp_path: Path) -> None:
    archive_languages(tmp_path, AUDIO, IDS[0], None, ("fr",))
    prefs = replace(PREFS, audio_languages=("fr", "de"), missing="fallback")
    report = job.download(tmp_path, prefs)
    assert results(report) == {"fr": "archived", "de": "unavailable"}
    assert report["archived"] and not job.requested and not report["items"][0]["fallback"]


def test_archived_request_does_not_archive_a_new_track(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [track("latin", "es-419")]
    job.download(tmp_path, replace(PREFS, audio_languages=("es",)))
    # Now the archived request gives the new track.
    job.metadata["formats"].append(track("spain", "es-ES", abr=129))
    report = job.download(tmp_path, replace(PREFS, audio_languages=("es", "es-ES")))
    assert report["downloaded"] and job.requested == ["spain"]
    assert files(tmp_path) == {f"{STEM}.es-419.m4a", f"{STEM}.es-ES.m4a"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es", f"youtube {IDS[0]} es-ES"]


def test_existing_file_is_kept_and_not_archived(job: Job, tmp_path: Path) -> None:
    existing = tmp_path / f"{STEM}.es.m4a"
    existing.write_text("user file")
    report = job.download(tmp_path)
    assert existing.read_text() == "user file" and job.requested == ["en"]
    assert results(report) == {"es": "existing", "en": "saved"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]
    assert f"Already in the folder, not changed: {existing.name}" in job.messages()

    report = job.download(tmp_path)
    assert report["existing"] == ["Sample"] and not report["archived"] and not job.requested
    existing.unlink()
    assert job.download(tmp_path)["downloaded"] and job.requested == ["es"]


def test_file_that_appears_during_the_download_is_kept(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    existing = tmp_path / f"{STEM}.es.m4a"

    def publish(source: Path, destination: Path) -> None:
        if destination == existing:
            destination.write_text("user file")
        publish_file(source, destination)

    monkeypatch.setattr("youtube_smart_downloader.engine.publish_file", publish)
    report = job.download(tmp_path)
    assert existing.read_text() == "user file"
    assert results(report) == {"es": "existing", "en": "saved"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]
    assert not list(tmp_path.glob(".ytsd-work/*"))


# Archive by quality


def add_opus(job: Job) -> None:
    job.metadata["formats"] += [
        track("es-opus", "es", "opus", abr=160),
        track("en-opus", "en", "opus", abr=96),
    ]


@pytest.mark.parametrize("order", [(PREFS, BEST), (BEST, PREFS)])
def test_another_quality_only_downloads_the_different_tracks(
    job: Job, tmp_path: Path, order: tuple[Preferences, Preferences]
) -> None:
    add_opus(job)
    first, second = order
    assert set(results(job.download(tmp_path, first)).values()) == {"saved"}
    saved = {name: (tmp_path / name).read_bytes() for name in files(tmp_path)}
    report = job.download(tmp_path, second)
    # The best English track is the same AAC one.
    assert job.requested == (["es-opus"] if second is BEST else ["es"])
    assert results(report) == {"es": "saved", "en": "archived"}
    assert files(tmp_path) == {f"{STEM}.es.m4a", f"{STEM}.es.opus", f"{STEM}.en.m4a"}
    assert all((tmp_path / name).read_bytes() == data for name, data in saved.items())
    entry = f"youtube {IDS[0]}"
    assert archive(tmp_path) == [f"{entry} {x}" for x in ("en", "en best", "es", "es best")]
    for prefs in order:
        assert job.download(tmp_path, prefs)["archived"] == ["Sample"] and not job.requested
        # The entry of a list is not even inspected.
        assert job.download(tmp_path, prefs, LINKS[:1])["archived"] and not job.inspected


def test_same_track_with_both_qualities_is_only_recorded(job: Job, tmp_path: Path) -> None:
    fragment = TimeRange(1, 4)
    archive_languages(tmp_path, AUDIO, IDS[0], fragment, ("es", "en"))
    source = [DownloadRequest(LINKS[0], fragment)]
    report = job.download(tmp_path, BEST, source)
    assert report["archived"] and job.inspected and not job.requested and not files(tmp_path)
    assert results(report) == {"es": "archived", "en": "archived"}
    assert f"youtube {IDS[0]} 1-4 es best" in archive(tmp_path)
    assert job.download(tmp_path, BEST, source)["archived"] and not job.inspected
    # The whole audio is another content.
    assert job.download(tmp_path, BEST)["downloaded"] and job.requested == ["es", "en"]


def test_entries_without_quality_are_the_compatible_ones(job: Job, tmp_path: Path) -> None:
    add_opus(job)
    recorded = "".join(f"youtube {IDS[0]} {x}\n" for x in ("en", "es"))
    (tmp_path / ".ytsd-audio.txt").write_text(recorded, encoding="utf-8")
    assert job.download(tmp_path, PREFS, LINKS[:1])["archived"] and not job.inspected
    assert (tmp_path / ".ytsd-audio.txt").read_text(encoding="utf-8") == recorded
    assert job.download(tmp_path, BEST, LINKS[:1])["downloaded"] and job.requested == ["es-opus"]


def test_fallback_is_archived_by_quality(job: Job, tmp_path: Path) -> None:
    add_opus(job)
    for audio in job.metadata["formats"]:
        if audio["language"] == "es":
            audio["format_note"] = "original"
    prefs = replace(PREFS, audio_languages=("fr",), missing="fallback")
    best = replace(prefs, audio_quality=BEST_AUDIO)
    assert job.download(tmp_path, prefs)["downloaded"] and job.requested == ["es"]
    assert job.download(tmp_path, best)["downloaded"] and job.requested == ["es-opus"]
    assert archive(tmp_path) == [f"youtube {IDS[0]} {x}" for x in ("original", "original best")]
    assert job.download(tmp_path, best)["archived"] and not job.requested


def test_language_that_the_video_lost_is_missing_for_the_other_quality(
    job: Job, tmp_path: Path
) -> None:
    archive_languages(tmp_path, AUDIO, IDS[0], None, ("fr",))
    report = job.download(tmp_path, replace(BEST, audio_languages=("fr", "es")))
    assert results(report) == {"fr": "unavailable", "es": "saved"}
    assert f"youtube {IDS[0]} fr best" not in archive(tmp_path)


def test_quality_does_not_change_the_archive_of_subtitles(tmp_path: Path) -> None:
    archive_languages(tmp_path, SUBTITLES, IDS[0], None, ("es",), audio_quality=BEST_AUDIO)
    path = tmp_path / ".ytsd-subtitles.txt"
    assert path.read_text(encoding="utf-8") == f"youtube {IDS[0]} es\n"
    for quality in (COMPATIBLE_AUDIO, BEST_AUDIO):
        assert archived_languages(
            tmp_path, SUBTITLES, IDS[0], None, ("es",), audio_quality=quality
        ) == ("es",)


# Failures


def test_one_failed_language_does_not_lose_the_others(job: Job, tmp_path: Path) -> None:
    job.errors["es"] = [FORBIDDEN]
    report = job.download(tmp_path)
    assert results(report) == {"es": "failed", "en": "saved"}
    assert "es (AAC): yt-dlp failed" in report["incomplete"][0] and report["downloaded"]
    assert "es (AAC) not saved" in job.messages()
    assert archive(tmp_path) == [f"youtube {IDS[0]} en"]
    assert job.download(tmp_path)["downloaded"] and job.requested == ["es"]


def test_video_fails_if_nothing_is_saved(job: Job, tmp_path: Path) -> None:
    job.errors = {"es": [FORBIDDEN], "en": [FORBIDDEN]}
    report = job.download(tmp_path)
    assert report["state"] == "completed_with_errors" and not report["downloaded"]
    assert "es (AAC): yt-dlp" in report["failed"][0] and "en (AAC): yt-dlp" in report["failed"][0]


def test_lost_part_does_not_recommend_another_quality(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(job.engine, "_run_resuming", Mock(side_effect=PartLost("HTTP error 404")))
    report = job.download(tmp_path)
    reason = "a part of the audio could not be downloaded: HTTP error 404"
    assert report["items"][0]["audio_files"][0]["reason"] == reason
    assert "quality" not in report["failed"][0] and not files(tmp_path)


def test_disk_failure_has_no_private_path(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = PermissionError(13, "Permission denied", str(tmp_path / "private"))
    monkeypatch.setattr(
        "youtube_smart_downloader.engine.publish_file", Mock(side_effect=[failure, None])
    )
    report = job.download(tmp_path)
    assert report["incomplete"] == ["Sample: es (AAC): file error: Permission denied"]


@pytest.mark.parametrize("damaged", [False, True])
def test_finished_work_is_published_later_only_if_it_is_valid(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, damaged: bool
) -> None:
    prefs = replace(PREFS, audio_languages=("es",))
    with monkeypatch.context() as locked:
        failure = Mock(side_effect=PermissionError(13, "Permission denied"))
        locked.setattr("youtube_smart_downloader.engine.publish_file", failure)
        assert job.download(tmp_path, prefs)["failed"]
    (staged,) = tmp_path.glob(".ytsd-work/*/*.final.m4a")
    valid = staged.read_text(encoding="utf-8")
    if damaged:
        staged.write_text("damaged", encoding="utf-8")
    assert job.download(tmp_path, prefs)["downloaded"]
    assert job.requested == (["es"] if damaged else [])
    assert (tmp_path / f"{STEM}.es.m4a").read_text(encoding="utf-8") == valid


def test_archive_and_cleaning_failures_keep_the_saved_files(
    job: Job, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failure = Mock(side_effect=PermissionError(13, "Permission denied"))
    monkeypatch.setattr("youtube_smart_downloader.engine.archive_languages", failure)
    monkeypatch.setattr(shutil, "rmtree", failure)
    report = job.download(tmp_path)
    assert report["downloaded"] and not report["failed"] and len(files(tmp_path)) == 2
    assert "could not record the audio as downloaded: Permission denied" in job.messages()
    assert "could not delete temporary files" in job.messages()


AAC = {"codec_type": "audio", "codec_name": "aac", "tags": {"language": "spa"}}
M4A = {"format_name": "mov,mp4,m4a", "duration": 10}


@pytest.mark.parametrize(
    "probed,error",
    [
        ({"streams": [AAC, AAC]}, "only one audio track"),
        ({"streams": []}, "only one audio track"),
        ({"streams": [{**AAC, "codec_type": "video"}]}, "only one audio track"),
        ({"streams": [{**AAC, "codec_name": "mp3"}]}, "wrong audio codec"),
        ({"streams": [{**AAC, "tags": {}}]}, "language tag"),
        ({"format": {**M4A, "format_name": "ogg"}}, "wrong container"),
        ({"format": {**M4A, "duration": 0}}, "no duration"),
        ({"format": {**M4A, "duration": 7.9}}, "shorter than expected"),
        ({"format": {**M4A, "duration": 8.1}}, ""),
        ({"format": {**M4A, "duration": 20}}, ""),
    ],
)
def test_file_is_validated_before_publishing(
    job: Job, tmp_path: Path, probed: Any, error: str
) -> None:
    job.probed = probed
    report = job.download(tmp_path, replace(PREFS, audio_languages=("es",)))
    if error:
        assert error in report["failed"][0] and not files(tmp_path) and not archive(tmp_path)
    else:
        assert report["downloaded"]


def test_fragment_that_is_too_long_is_not_published(job: Job, tmp_path: Path) -> None:
    job.probed = {"format": {**M4A, "duration": 5.1}}
    source = DownloadRequest(LINKS[0], TimeRange(1, 4))
    report = job.download(tmp_path, replace(PREFS, audio_languages=("es",)), source)
    assert "longer than expected" in report["failed"][0]


def test_temporary_limit_is_waited_for_once(job: Job, tmp_path: Path) -> None:
    job.errors["es"] = [TOO_MANY]
    report = job.download(tmp_path, replace(PREFS, retry_wait_seconds=120))
    assert job.waits == [120] and job.requested == ["es", "es", "en"]
    assert results(report) == {"es": "saved", "en": "saved"}


def test_persistent_limit_stops_the_list_and_keeps_the_saved_files(
    job: Job, tmp_path: Path
) -> None:
    job.errors["en"] = [TOO_MANY] * 2
    prefs = replace(PREFS, audio_languages=("es", "en", "original"))
    job.metadata["formats"].append(track("fr", "fr", format_note="original"))
    report = job.download(tmp_path, prefs, LINKS[:2])
    assert report["state"] == "stopped" and report["not_processed"] == [LINKS[1]]
    assert report["failed"] and not report["downloaded"] and not report["incomplete"]
    assert results(report) == {"es": "saved", "en": "failed", "original": "not_processed"}
    assert files(tmp_path) == {f"001 - {STEM}.es.m4a"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es"]


def test_cancellation_keeps_and_archives_the_saved_files(job: Job, tmp_path: Path) -> None:
    def cancel(name: str) -> None:
        if name == "en":
            job.engine.cancel()
            raise Cancelled()

    job.before_request = cancel
    with pytest.raises(Cancelled):
        job.download(tmp_path)
    report = job.engine.report
    assert report and report["items"][0]["status"] == "cancelled"
    assert results(report) == {"es": "saved", "en": "not_processed"}
    assert files(tmp_path) == {f"{STEM}.es.m4a"}
    assert archive(tmp_path) == [f"youtube {IDS[0]} es"]


def test_progress_never_goes_back(job: Job, tmp_path: Path) -> None:
    job.errors["en"] = [FORBIDDEN]
    job.download(tmp_path, PREFS, LINKS[:2])
    shown = [
        (step - 1 + float(percentage.rstrip("%")) / 100) / total
        for step, total, percentage in (call.args for call in job.progress.call_args_list)
    ]
    assert shown == sorted(shown) and shown[-1] == 1
    assert {0.125, 0.25, 0.375, 0.5, 0.625} <= set(shown)


def test_language_code_of_the_container() -> None:
    assert container_language("es-419") == "spa" and container_language("") == "und"


# Narrator tracks


def test_ignored_narrator_is_never_downloaded(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [
        track("es", "es"),
        track("es-desc", "es-desc", abr=129, language_preference=-10),
    ]
    # Without the ignored track, the name needs no ending.
    job.download(tmp_path / "on", replace(PREFS, audio_languages=("es", "original", "auto")))
    assert files(tmp_path / "on") == {f"{STEM}.es.m4a"}
    prefs = replace(PREFS, audio_languages=("es",), ignore_narrator_tracks=False)
    job.download(tmp_path / "off", prefs)
    assert files(tmp_path / "off") == {f"{STEM}.es-desc.m4a"}


def test_narrator_known_only_by_its_note_shares_the_label(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [
        track("normal", "es", language_preference=10),
        track("narrator", "es", abr=129, format_note="Spanish descriptive"),
    ]
    prefs = replace(PREFS, audio_languages=("es", "original"))
    job.download(tmp_path / "on", prefs)
    assert files(tmp_path / "on") == {f"{STEM}.es.m4a"}
    job.download(tmp_path / "off", replace(prefs, ignore_narrator_tracks=False))
    assert files(tmp_path / "off") == {f"{STEM}.es.m4a", f"{STEM}.es.original.m4a"}


def test_archived_language_does_not_depend_on_the_narrator(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [track("es", "es"), track("es-desc", "es-desc", abr=129)]
    prefs = replace(PREFS, audio_languages=("es",))
    job.download(tmp_path, prefs)
    report = job.download(tmp_path, replace(prefs, ignore_narrator_tracks=False))
    assert report["archived"] and not job.requested and files(tmp_path) == {f"{STEM}.es.m4a"}


HINT = 'turn off "Ignore narrator tracks" in Advanced settings'


@pytest.mark.parametrize("normal", [[], [track("es-surround", "es", "ec-3")]])
def test_log_explains_a_language_with_only_a_narrator(
    job: Job, tmp_path: Path, normal: list[Any]
) -> None:
    job.metadata["formats"] = [track("en", "en"), track("es-desc", "es-desc"), *normal]
    report = job.download(tmp_path, replace(PREFS, audio_languages=("es", "en", "fr")))
    assert results(report) == {"es": "unavailable", "en": "saved", "fr": "unavailable"}
    explained = f"es (Its narrator tracks are ignored. To use them, {HINT})"
    assert f"{explained}, fr (Requested audio language not identified)" in job.messages()


def test_archived_language_and_another_with_only_a_narrator(job: Job, tmp_path: Path) -> None:
    job.metadata["formats"] = [track("en", "en"), track("es-desc", "es-desc")]
    job.download(tmp_path, replace(PREFS, audio_languages=("en",)))
    job.status.reset_mock()
    report = job.download(tmp_path)
    assert results(report) == {"en": "archived", "es": "unavailable"}
    assert HINT in job.messages()


@pytest.mark.parametrize("missing", ["skip", "fallback"])
def test_only_narrator_tracks_do_not_save_another_language(
    job: Job, tmp_path: Path, missing: str
) -> None:
    job.metadata["formats"] = [track("en-desc", "en-desc")]
    prefs = replace(PREFS, audio_languages=("fr",), missing=missing)
    report = job.download(tmp_path, prefs)
    assert report["omitted"] and not job.requested
    messages = job.messages()
    assert "Original/default audio: Its narrator tracks are ignored\n" in messages
    assert "No independent audio" not in messages and "fr (Requested" in messages
    # Turning the setting off only helps if the original audio is accepted.
    assert ("Ignore narrator tracks" in messages) is (missing == "fallback")
    report = job.download(tmp_path, replace(prefs, ignore_narrator_tracks=False))
    assert bool(report["downloaded"]) is (missing == "fallback")
