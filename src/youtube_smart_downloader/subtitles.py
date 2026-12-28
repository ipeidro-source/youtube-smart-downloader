"""Check and clip SubRip text without losing cues that cross a cut boundary."""

from __future__ import annotations

import re
from collections.abc import Iterator

_TIMING = re.compile(
    r"^(\d{2,}):(\d{2}):(\d{2})[,.](\d{3})\s+-->\s+"
    r"(\d{2,}):(\d{2}):(\d{2})[,.](\d{3})(.*)$"
)


def _cues(text: str) -> Iterator[tuple[re.Match[str], list[str]]]:
    """Give the times and the lines of text of each cue.

    A blank line can be part of the text, so only the next times end a cue. The text is given
    without blank lines, because many players would end the cue there. Raise ValueError if the
    times are not valid.
    """
    lines = text.splitlines()
    timings: list[tuple[int, re.Match[str]]] = []
    for index, line in enumerate(lines):
        if match := _TIMING.fullmatch(line):
            timings.append((index, match))
        elif "-->" in line:
            before = _header(lines, index) - 1
            if before < 0 or not lines[before].strip():
                raise ValueError("Invalid converted subtitle timing")
    ends = [_header(lines, index) for index, _match in timings[1:]] + [len(lines)]
    for (index, match), end in zip(timings, ends, strict=False):
        yield match, [line for line in lines[index + 1 : end] if line.strip()]


def _header(lines: list[str], timing: int) -> int:
    """Return the first line of a cue: its number, if it has one, or its times."""
    has_number = (
        timing > 0
        and lines[timing - 1].strip().isdecimal()
        and (timing == 1 or not lines[timing - 2].strip())
    )
    return timing - 1 if has_number else timing


def has_text(text: str) -> bool:
    """Tell whether any SubRip cue shows something."""
    return any(lines for _match, lines in _cues(text))


def clip_subrip(text: str, start: float, end: float | None) -> str:
    """Keep the SubRip cues inside the range and move them to start at zero."""

    def milliseconds(parts: tuple[str, ...]) -> int:
        h, m, s, ms = map(int, parts)
        return ((h * 60 + m) * 60 + s) * 1000 + ms

    def timestamp(value: int) -> str:
        seconds, ms = divmod(value, 1000)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"

    offset = round(start * 1000)
    limit = round(end * 1000) if end is not None else None
    cues: list[str] = []
    for match, lines in _cues(text):
        cue_start = max(offset, milliseconds(match.groups()[:4]))
        cue_end = milliseconds(match.groups()[4:8])
        if limit is not None:
            cue_end = min(limit, cue_end)
        if cue_end <= cue_start:
            continue
        timing = (
            f"{timestamp(cue_start - offset)} --> {timestamp(cue_end - offset)}{match.group(9)}"
        )
        cues.append("\n".join([str(len(cues) + 1), timing, *lines]))
    return "\n\n".join(cues) + ("\n" if cues else "")
