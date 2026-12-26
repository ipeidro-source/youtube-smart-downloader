from pathlib import Path

import pytest

from youtube_smart_downloader.core import (
    Preferences,
    describe_format,
    download_args,
    language_matches,
    output_template,
    player_challenge_failed,
    safe_name,
    select_audio,
    select_video,
    valid_youtube_url,
)

FORMATS = [
    {"format_id": "v1080", "height": 1080, "vcodec": "avc1", "acodec": "none", "tbr": 1500},
    {"format_id": "v720", "height": 720, "vcodec": "vp9", "acodec": "none", "tbr": 800},
    {"format_id": "a_es", "vcodec": "none", "acodec": "opus", "language": "es", "abr": 128},
    {"format_id": "a_es_ES", "vcodec": "none", "acodec": "opus", "language": "es-ES", "abr": 110},
    {"format_id": "a_latam", "vcodec": "none", "acodec": "opus", "language": "es-419", "abr": 130},
    {"format_id": "a_en", "vcodec": "none", "acodec": "opus", "language": "en", "abr": 150},
    {"format_id": "a_unknown", "vcodec": "none", "acodec": "opus", "abr": 190},
]


def test_explicit_spanish_region_not_confused_with_generic() -> None:
    result = select_audio(FORMATS, "es-ES")
    assert result.format_id == "a_es_ES"
    assert result.verified


def test_latam_exact() -> None:
    assert select_audio(FORMATS, "es-419").format_id == "a_latam"


def test_spanish_general_uses_labelled_track() -> None:
    assert select_audio(FORMATS, "es").format_id == "a_latam"


def test_missing_language_is_not_silently_substituted() -> None:
    tracks = [f for f in FORMATS if f.get("language") != "es-ES"]
    assert select_audio(tracks, "es-ES").format_id is None
    assert select_audio([FORMATS[-1]], "es").format_id is None


def test_language_matching_boundaries() -> None:
    assert language_matches("en-US", "en")
    assert language_matches("es-419", "es")
    assert not language_matches("es-419", "es-ES")
    assert not language_matches("fr", "en")


def test_video_quality_cap() -> None:
    assert select_video(FORMATS, "best") == "v1080"
    assert select_video(FORMATS, "720") == "v720"
    assert select_video(FORMATS, "480") is None


def test_explicit_mux_prevents_accidental_audio_mix() -> None:
    args = download_args(
        "https://www.youtube.com/watch?v=abcdefghijk",
        Path("C:/temp"),
        "v1080",
        "a_es_ES",
        "best",
        3,
    )
    assert args[args.index("-f") + 1] == "v1080+a_es_ES"
    assert args[args.index("-o") + 1] == "%(id)s.%(ext)s"
    # The engine archives only after verification and publication.
    assert "--download-archive" not in args
    assert "--ignore-errors" not in args
    assert "--recode-video" in args


def test_safe_names() -> None:
    assert safe_name("Season: 1 / Act?") == "Season_ 1 _ Act_"
    assert safe_name(" . ") == "Playlist"
    assert "%(title)" in output_template()
    assert safe_name("CON") == "_CON"
    assert safe_name("nul.txt") == "_nul.txt"


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://www.youtube.com/playlist?list=abc", True),
        ("https://youtu.be/abcdefghijk", True),
        ("https://evil.youtube.com.example.com/watch?v=x", False),
        ("file:///etc/passwd", False),
        ("https://youtube.com.evil.com", False),
    ],
)
def test_youtube_validation(url: str, expected: bool) -> None:
    assert valid_youtube_url(url) is expected


def test_preferences_reject_invalid() -> None:
    with pytest.raises(ValueError):
        Preferences(language="bad").validate()


def test_generic_spanish_is_never_proof_of_spain() -> None:
    assert not language_matches("es", "es-ES")
    assert language_matches(" ES_es ", "es-ES")
    assert select_audio([FORMATS[2]], "es-ES").format_id is None


def test_zero_language_preference_beats_negative_and_missing() -> None:
    tracks = [
        {**FORMATS[2], "format_id": "preferred", "language_preference": 0, "abr": 64},
        {**FORMATS[2], "format_id": "other", "language_preference": -0.5, "abr": 256},
        {**FORMATS[2], "format_id": "missing", "language_preference": None, "abr": 320},
    ]
    assert select_audio(tracks, "auto").format_id == "preferred"
    assert select_audio(tracks, "original").format_id == "preferred"


@pytest.mark.parametrize(
    "note,verified",
    [
        ("Spanish (original)", True),
        ("original", True),
        ("not original", False),
        ("originality", False),
        ("Spanish (default)", False),
    ],
)
def test_original_requires_an_explicit_marker(note: str, verified: bool) -> None:
    result = select_audio([{**FORMATS[2], "format_note": note}], "original")
    assert result.verified is verified


def test_unknown_video_height_cannot_bypass_quality_cap() -> None:
    assert select_video([dict(FORMATS[0], height=None)], "720") is None


def test_download_arguments_refuse_implicit_format_fallback(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        download_args("https://youtu.be/abcdefghijk", tmp_path, "", "a_es", "best", None)


def test_format_descriptions_do_not_guess_properties_from_ids() -> None:
    result = describe_format({"format_id": "625"}, audio=False)
    assert result["id"] == "625"
    assert result["height"] is None
    assert result["description"] == "Unknown resolution | Unknown frame rate | unknown"


@pytest.mark.parametrize(
    "line",
    [
        'WARNING: [youtube] [jsc] Error solving n challenge request using "deno" provider: x',
        "WARNING: [youtube] abcdefghijk: n challenge solving failed: Some formats may be missing.",
        "WARNING: [youtube] abcdefghijk: Signature extraction failed: Some formats may be missing",
        "WARNING: [youtube] abcdefghijk: nsig extraction failed: You may experience throttling",
    ],
)
def test_player_challenge_failure_lines_are_detected(line: str) -> None:
    assert player_challenge_failed(line)


@pytest.mark.parametrize(
    "line",
    [
        "[youtube] [jsc:deno] Solving JS challenges using deno",
        "[debug] [youtube] [jsc] JS Challenge Providers: bun (unavailable), deno",
        "ERROR: [youtube] abcdefghijk: This video is not available",
        "WARNING: [youtube] abcdefghijk: Some web client https formats have been skipped",
    ],
)
def test_unrelated_lines_are_not_player_challenge_failures(line: str) -> None:
    assert not player_challenge_failed(line)
