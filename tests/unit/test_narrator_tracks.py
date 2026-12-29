"""Selection and explanation of the tracks in which a narrator tells what happens on screen."""

from itertools import product
from typing import Any

import pytest

from youtube_smart_downloader.core import (
    AUDIO_QUALITIES,
    BEST_AUDIO,
    NO_AUDIO_TRACKS,
    Preferences,
    accepted_formats,
    missing_audio_reason,
    resolve_audio_files,
    resolve_tracks,
)

FALLBACK = '• In Advanced settings, set "If no requested audio" to "Use original/default".'
AUDIO_NAMES = {"mp4a.40.2": "m4a", "opus": "webm", "ec-3": "mp4"}


def track(name: str, language: str | None, codec: str = "mp4a.40.2", **values: Any) -> Any:
    return {
        "format_id": name,
        "language": language,
        "acodec": codec,
        "vcodec": "none",
        "ext": AUDIO_NAMES[codec],
        "abr": 128,
        **values,
    }


def narrator(language: str, codec: str = "mp4a.40.2", **values: Any) -> Any:
    """Return a track as yt-dlp describes the ones of a direct format."""
    values = {"abr": 129, "language_preference": -10, **values}
    return track("narrator", f"{language}-desc", codec, **values)


def setting(on: bool) -> str:
    return f"narrator tracks {'ignored' if on else 'accepted'}"


def selected(
    formats: list[Any],
    request: str,
    *,
    ignore: bool = True,
    only_audio: bool = False,
    quality: str = BEST_AUDIO,
    missing: str = "skip",
) -> str | None:
    """Return the track that a video, or only its audio, would have."""
    prefs = Preferences(
        audio_languages=(request,),
        missing=missing,
        audio_quality=quality,
        video_audio_quality=quality,
        ignore_narrator_tracks=ignore,
    )
    if only_audio:
        files, _missing = resolve_audio_files(accepted_formats(formats, prefs), (request,), quality)
        return files[0].choice.format_id if files else None
    plan = resolve_tracks({"formats": formats}, prefs)
    return plan.audios[0].format_id if plan.audios else None


def reason(
    formats: list[Any], *requested: str, only_audio: bool = False, fallback: bool = False
) -> str:
    """Return the reason of a video omitted while the narrator tracks are ignored."""
    return missing_audio_reason(
        accepted_formats(formats, Preferences()),
        requested,
        only_audio=only_audio,
        offered=formats,
        fallback=fallback,
    )


def turn_off(names: str) -> str:
    return (
        '• In Advanced settings, turn off "Ignore narrator tracks" to use the '
        f"{names} audio with a narrator."
    )


# Selection


@pytest.mark.parametrize(
    "values,expected",
    [
        ({"language": "en-desc"}, True),
        ({"language": "es-ES-desc"}, True),
        ({"language": "es_419_DESC"}, True),
        ({"language": "desc"}, True),
        ({"format_note": "English descriptive, medium"}, True),
        ({"format_note": "Descriptive"}, True),
        ({"language": "en-description"}, False),
        ({"language": "en-desc-US"}, False),
        ({"language": "xdesc"}, False),
        ({"format_note": "nondescriptive"}, False),
        ({"format_note": "Description"}, False),
        ({"format_note": None}, False),
    ],
)
def test_marks_of_a_narrator(values: Any, expected: bool) -> None:
    formats = [{**track("a", "en"), **values}]
    assert accepted_formats(formats, Preferences()) == ([] if expected else formats)
    assert accepted_formats(formats, Preferences(ignore_narrator_tracks=False)) == formats


def test_only_audio_tracks_are_ignored() -> None:
    video = {"format_id": "v", "vcodec": "vp9", "acodec": "none", "language": "en-desc"}
    assert accepted_formats([video, narrator("en")], Preferences()) == [video]


@pytest.mark.parametrize("only_audio", [True, False])
@pytest.mark.parametrize("quality", AUDIO_QUALITIES)
@pytest.mark.parametrize(
    "language,requests",
    [
        ("en", ("en",)),
        ("en-US", ("en", "en-US")),
        ("es-419", ("es", "es-419")),
        ("es-ES", ("es", "es-ES")),
    ],
)
def test_the_setting_decides_between_a_normal_track_and_a_narrator(
    language: str, requests: tuple[str, ...], only_audio: bool, quality: str
) -> None:
    normal, described = track("normal", language), narrator(language)
    for formats, request in product(([normal, described], [described, normal]), requests):
        for ignore, expected in ((True, "normal"), (False, "narrator")):
            assert expected == selected(
                formats, request, ignore=ignore, only_audio=only_audio, quality=quality
            ), setting(ignore)
        assert selected([described], request, only_audio=only_audio, quality=quality) is None
        assert selected([described], request, ignore=False, only_audio=only_audio) == "narrator"
    for request in ("original", "auto"):
        formats = [normal, described]
        for ignore in (True, False):
            # The preference of the extractor goes before the bitrate.
            assert "normal" == selected(
                formats, request, ignore=ignore, only_audio=only_audio, quality=quality
            ), setting(ignore)
        assert selected([described], request, only_audio=only_audio, quality=quality) is None
        assert selected([described], request, ignore=False, only_audio=only_audio) == "narrator"


@pytest.mark.parametrize("request_", ["es-419", "es-MX", "en"])
def test_narrator_of_another_region_is_not_accepted(request_: str) -> None:
    assert selected([narrator("es-ES")], request_, ignore=False) is None


def test_narrator_without_language_satisfies_no_language() -> None:
    formats = [track("a", "desc")]
    assert selected(formats, "es", ignore=False) is None
    assert selected(formats, "original", ignore=False) == "a"


@pytest.mark.parametrize("only_audio", [True, False])
def test_compressed_dynamic_range(only_audio: bool) -> None:
    formats = [track("140-drc", "es", abr=130), narrator("es", abr=100)]
    assert selected(formats, "es", only_audio=only_audio) == "140-drc"
    assert selected(formats, "es", ignore=False, only_audio=only_audio) == "narrator"


def test_fallback_never_uses_a_narrator() -> None:
    formats = [track("en", "en", language_preference=-1), narrator("es", language_preference=10)]
    assert selected(formats, "fr", missing="fallback") == "en"
    assert selected(formats[1:], "fr", missing="fallback") is None
    assert selected(formats[1:], "fr", missing="fallback", ignore=False) == "narrator"


# Explanation


def test_reason_of_a_language_with_only_a_narrator() -> None:
    formats = [track("en", "en"), narrator("es")]
    assert reason(formats, "es").splitlines() == [
        "This video has no Spanish (any region) audio. It has: English (no region).",
        "The only Spanish (any region) audio has a narrator, and it is ignored.",
        "To download it, do one of these:",
        FALLBACK,
        turn_off("Spanish (any region)"),
    ]
    # Only the languages that it would give are mentioned.
    text = reason(formats, "fr", "es")
    assert "The only Spanish (any region) audio has a narrator" in text
    assert text.endswith(turn_off("Spanish (any region)"))
    assert "narrator" not in reason(formats, "fr")


@pytest.mark.parametrize("only_audio", [True, False])
def test_reason_when_every_track_has_a_narrator(only_audio: bool) -> None:
    formats = [narrator("en")]
    french = (
        "This video has no French audio. "
        "The only audio of the video has a narrator, and it is ignored."
    )
    # Without the fallback, the setting would not give French.
    assert reason(formats, "fr", only_audio=only_audio) == french
    assert reason(formats, "fr", only_audio=only_audio, fallback=True).splitlines() == [
        french,
        "To download it:",
        turn_off("original"),
    ]
    assert reason(formats, "en", only_audio=only_audio).splitlines() == [
        french.replace("French", "English (any region)"),
        "To download it:",
        turn_off("English (any region)"),
    ]


def test_reason_of_only_the_audio_depends_on_the_formats() -> None:
    surround = track("surround", "es", "ec-3")
    text = reason([surround, narrator("es")], "es", only_audio=True)
    assert text.splitlines() == [
        "This video has no Spanish (any region) audio in a supported format (AAC or Opus). "
        "None of its audio without a narrator can be saved without converting it.",
        "The only Spanish (any region) audio in a supported format (AAC or Opus) has a narrator, "
        "and it is ignored.",
        "To download it:",
        turn_off("Spanish (any region)"),
    ]
    # The setting would not help if the narrator track cannot be saved either.
    for formats in ([surround, narrator("es", "ec-3")], [narrator("es", "ec-3")]):
        for fallback in (False, True):
            text = reason(formats, "es", only_audio=True, fallback=fallback)
            assert "no Spanish (any region) audio in a supported format" in text
            assert "Ignore narrator" not in text


def test_reason_of_an_original_that_cannot_be_saved() -> None:
    formats = [track("surround", "en", "ec-3"), narrator("en")]
    assert reason(formats, "fr", only_audio=True, fallback=True).splitlines() == [
        "This video has no French audio. "
        "None of its audio without a narrator can be saved without converting it.",
        "The only original audio in a supported format (AAC or Opus) has a narrator, "
        "and it is ignored.",
        "To download it:",
        turn_off("original"),
    ]


def test_reasons_of_each_missing_file() -> None:
    offered = [track("en", "en"), narrator("de"), narrator("es", "ec-3")]
    formats = accepted_formats(offered, Preferences())
    _files, missing = resolve_audio_files(formats, ("de", "es", "fr"), BEST_AUDIO, offered)
    assert missing["de"].startswith("Its narrator tracks are ignored.")
    assert missing["es"] == "Not available in a supported format (AAC or Opus)"
    assert missing["fr"] == "Requested audio language not identified"


def test_reason_with_the_setting_off_lists_each_language_once() -> None:
    formats = [track("es", "es"), narrator("es"), track("a", "desc")]
    text = missing_audio_reason(formats, ("es-ES",))
    assert "It has: unknown language, Spanish (no region).\n" in text
    assert "Ignore narrator" not in text and '"Spanish (any region)"' in text


def test_video_without_audio_does_not_mention_the_narrator() -> None:
    assert reason([], "es") == NO_AUDIO_TRACKS
