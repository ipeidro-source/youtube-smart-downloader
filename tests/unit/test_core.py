from pathlib import Path
from typing import Any

import pytest

from youtube_smart_downloader import platforms
from youtube_smart_downloader.core import (
    MAX_NAME_BYTES,
    MAX_NAME_LENGTH,
    FileName,
    Preferences,
    describe_format,
    download_args,
    language_matches,
    missing_audio_reason,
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


def video(format_id: str, protocol: str, tbr: int, height: int = 1080, fps: int = 30) -> Any:
    return {
        "format_id": format_id,
        "protocol": protocol,
        "tbr": tbr,
        "height": height,
        "fps": fps,
        "vcodec": "vp9",
        "acodec": "none",
    }


@pytest.mark.parametrize(
    "hls,expected",
    [
        (video("hls", "m3u8_native", 4468), "direct"),
        (video("hls", "m3u8", 4468), "direct"),
        (video("hls", "m3u8_native", 100, height=1440), "hls"),
        (video("hls", "m3u8_native", 100, fps=60), "hls"),
        (video("hls", "m3u8_native", 9000, height=720, fps=60), "direct"),
    ],
)
def test_hls_is_only_preferred_for_height_or_frame_rate(hls: Any, expected: str) -> None:
    direct = video("direct", "https", 2068)
    assert select_video([direct, hls], "best") == expected
    assert select_video([hls, direct], "best") == expected


def test_order_without_hls_or_with_hls_only_still_uses_bitrate() -> None:
    for protocol in ("https", "m3u8_native"):
        formats = [video("high", protocol, 900), video("low", protocol, 800)]
        assert select_video(formats, "best") == "high"
    # The quality limit applies before the order.
    formats = [video("direct", "https", 900), video("hls", "m3u8_native", 800, height=720)]
    assert select_video(formats, "720") == "hls"


def test_missing_audio_reason_lists_available_languages_once() -> None:
    tracks = [
        {**FORMATS[5], "language": language, "format_id": str(index)}
        for index, language in enumerate(("en", "en", "es-419", "tlh", None))
    ]
    assert missing_audio_reason(tracks, ("es-ES", "fr")) == (
        "This video has no Spanish (Spain) or French audio. It has: unknown language, "
        "English (no region), Spanish (Latin America), tlh.\n"
        "To download it:\n"
        '• In Advanced settings, set "If no requested audio" to "Use original/default".'
    )


@pytest.mark.parametrize(
    "requested,language,option",
    [
        ("es-ES", "es", '"Spanish (any region)"'),
        ("pt-BR", "pt", '"Portuguese (any region)"'),
        ("fr-CA", "fr", '"French (any region)"'),
        ("es-ES", "es-419", None),
        ("fr", "es", None),
    ],
)
def test_any_region_is_suggested_only_for_a_generic_track(
    requested: str, language: str, option: str | None
) -> None:
    tracks = [{**FORMATS[5], "language": language}]
    assert select_audio(tracks, requested).format_id is None
    reason = missing_audio_reason(tracks, (requested,))
    if option:
        assert reason.splitlines()[1:] == [
            "To download it, do one of these:",
            f"• Choose {option} as the audio language.",
            '• In Advanced settings, set "If no requested audio" to "Use original/default".',
        ]
    else:
        assert "Choose" not in reason


def test_no_independent_audio_reason() -> None:
    assert missing_audio_reason(FORMATS[:2], ("es-ES",)) == "No independent audio tracks"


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
    # Without it, yt-dlp publishes a gap instead of failing.
    assert "--abort-on-unavailable-fragments" in args
    assert "--recode-video" in args


def test_safe_names() -> None:
    assert safe_name("Season: 1 / Act?") == "Season_ 1 _ Act_"
    assert safe_name(" . ") == "Playlist"
    assert "%(title)" in output_template()
    assert safe_name("CON") == "_CON"
    assert safe_name("nul.txt") == "_nul.txt"


@pytest.mark.parametrize("suffix", [" [0-10s]", " [90-infs]", " [35990-36000s]"])
def test_safe_name_keeps_the_whole_suffix(suffix: str) -> None:
    room = MAX_NAME_LENGTH - len(suffix)
    assert safe_name("Title: 1", suffix) == "Title_ 1" + suffix
    for length in (room - 1, room):
        assert safe_name("x" * length, suffix) == "x" * length + suffix
    for length in (room + 1, MAX_NAME_LENGTH, 3 * MAX_NAME_LENGTH):
        assert safe_name("x" * length, suffix) == "x" * room + suffix
    # The cut does not leave spaces or dots before the suffix.
    assert safe_name("x" * (room - 2) + ". " + "y" * 9, suffix) == "x" * (room - 2) + suffix


def test_safe_name_without_suffix_is_cut_at_the_limit() -> None:
    assert safe_name("x" * MAX_NAME_LENGTH) == "x" * MAX_NAME_LENGTH
    assert safe_name("x" * (MAX_NAME_LENGTH + 1)) == "x" * MAX_NAME_LENGTH
    assert safe_name("x" * (MAX_NAME_LENGTH - 1) + " y") == "x" * (MAX_NAME_LENGTH - 1)


ENDINGS = [".mkv", ".mp4", ".es-419.srt", ".es-ES.original.opus", ".en.automatic.m4a"]


@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize("prefix,suffix", [("", ""), ("001 - ", ""), ("012 - ", " [75-90s]")])
@pytest.mark.parametrize("character", ["あ", "ж", "😀", "か\u3099"])
def test_long_title_outside_windows_fits_in_bytes(
    monkeypatch: pytest.MonkeyPatch, ending: str, prefix: str, suffix: str, character: str
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "linux")
    end = f"{suffix} [abcdefghijk]{ending}"
    name = FileName(character * 150, "abcdefghijk", prefix, suffix).complete(ending)
    assert name.startswith(prefix) and name.endswith(end)
    title = name.removeprefix(prefix).removesuffix(end)
    assert title and (character * 150).startswith(title)
    size = len(name.encode())
    assert size <= MAX_NAME_BYTES
    # Nothing is removed if it is not necessary.
    assert len(title + suffix) == MAX_NAME_LENGTH or size > MAX_NAME_BYTES - 4


@pytest.mark.parametrize("extra", [0, 1])
def test_name_is_only_shortened_over_the_limit_in_bytes(
    monkeypatch: pytest.MonkeyPatch, extra: int
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "macos")
    end = " [abcdefghijk].mkv"
    title = "あ" * ((MAX_NAME_BYTES - len(end)) // 3)
    title += "x" * (MAX_NAME_BYTES - len(end) - len(title.encode()) + extra)
    name = FileName(title, "abcdefghijk").complete(".mkv")
    assert name == title[: len(title) - extra] + end


def test_long_folder_name_fits_in_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "linux")
    assert safe_name("あ" * 100) == "あ" * 85
    # The cut does not leave an ending that Windows would remove.
    assert safe_name("あ" * 84 + " .あ") == "あ" * 84
    # The prefix of a reserved name is included in the limit.
    assert safe_name("CON." + "あ" * 90) == "_CON." + "あ" * 83


def test_names_on_windows_do_not_have_the_limit_in_bytes(windows: None) -> None:
    title = "あ" * 150
    assert safe_name(title) == "あ" * MAX_NAME_LENGTH
    name = FileName(title, "abcdefghijk", "001 - ", " [1-2s]").complete(".es.srt")
    assert name == f"001 - {'あ' * (MAX_NAME_LENGTH - 7)} [1-2s] [abcdefghijk].es.srt"


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
@pytest.mark.parametrize(
    "title,expected",
    [("Season: 1 / Act?", "Season_ 1 _ Act_"), ("日本語", "日本語"), ("nul", "_nul")],
)
def test_short_names_are_the_same_on_every_system(
    monkeypatch: pytest.MonkeyPatch, system: platforms.System, title: str, expected: str
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    name = FileName(title, "abcdefghijk", "001 - ").complete(".mkv")
    assert name == f"001 - {expected} [abcdefghijk].mkv"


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


@pytest.mark.parametrize("preference,verified", [(10, True), (5, False), (0, False), (None, False)])
def test_preference_of_original_tracks_is_a_marker(preference: int | None, verified: bool) -> None:
    result = select_audio([{**FORMATS[2], "language_preference": preference}], "original")
    assert result.verified is verified
    assert result.reason.startswith("Track marked as original") is verified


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
