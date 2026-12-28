import pytest

from youtube_smart_downloader.subtitles import clip_subrip, has_text


def test_clips_both_boundaries_and_preserves_text() -> None:
    source = (
        "1\n00:00:00,000 --> 00:00:00,500\nBefore\n\n"
        "2\n00:00:00,500 --> 00:00:01,500\nCross start\nSecond line\n\n"
        "3\n00:00:01,500 --> 00:00:02,500\nCross end\n\n"
        "4\n00:00:02,500 --> 00:00:03,000\nAfter\n"
    )
    assert clip_subrip(source, 1, 2) == (
        "1\n00:00:00,000 --> 00:00:00,500\nCross start\nSecond line\n\n"
        "2\n00:00:00,500 --> 00:00:01,000\nCross end\n"
    )


def test_no_overlapping_cues_and_open_end() -> None:
    source = "1\n00:00:00,000 --> 00:00:01,000\nHello\n"
    assert clip_subrip(source, 1, 2) == ""
    assert clip_subrip(source, 0, None) == source


def test_invalid_timing_fails_instead_of_silently_publishing() -> None:
    with pytest.raises(ValueError, match="timing"):
        clip_subrip("1\ninvalid --> invalid\nHello\n", 1, 2)


@pytest.mark.parametrize(
    "source,expected",
    [
        ("", False),
        ("1\n00:00:00,000 --> 00:00:01,000\n", False),
        ("1\n00:00:00,000 --> 00:00:01,000\n \n\n2\n00:00:01,000 --> 00:00:02,000\nHello\n", True),
        ("<html>Not a subtitle</html>", False),
    ],
)
def test_only_cues_with_text_count(source: str, expected: bool) -> None:
    assert has_text(source) is expected


def test_blank_lines_inside_a_cue_do_not_lose_its_text() -> None:
    source = (
        "1\n00:00:00,160 --> 00:00:02,869\n \nhello world\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nhola\n\n2024\n\nmundo\n\n"
        "3\n00:00:04,000 --> 00:00:05,000\na --> b\n"
    )
    assert has_text(source)
    assert clip_subrip(source, 0, None) == (
        "1\n00:00:00,160 --> 00:00:02,869\nhello world\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nhola\n2024\nmundo\n\n"
        "3\n00:00:04,000 --> 00:00:05,000\na --> b\n"
    )


def test_invalid_timing_of_a_later_cue_fails() -> None:
    with pytest.raises(ValueError, match="timing"):
        clip_subrip("1\n00:00:00,000 --> 00:00:01,000\nHello\n\n2\nbad --> bad\nBye\n", 0, None)
