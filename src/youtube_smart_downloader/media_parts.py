"""Recognize in the output of yt-dlp a lost part, and the tracks that are certainly complete."""

from __future__ import annotations

import re
from pathlib import PureWindowsPath

_DOWNLOADER = re.compile(r"^\[debug\] Invoking \S+ downloader on ")
_PARTS = re.compile(r"^\[[\w:]+\] Total fragments: ")
# After its last attempt, yt-dlp writes an empty error line and the cause in the next one.
_GIVEN_UP = re.compile(r"^\[download\] Got error: .*\. Giving up after \d+ retries$")
_EMPTY = re.compile(r"^ERROR: (?:Did not get any data blocks|fragment \d+ not found)\b")
_DESTINATION = re.compile(r"^\[download\] Destination: (.+)$")
_MERGER = "[Merger] "
_HTTP_ERROR = re.compile(r"\bHTTP Error (\d{3})\b")

# FFmpeg writes these messages and continues, so its result has a gap.
_SKIPPED = re.compile(
    r"\[[^\[\]]+ @ [^\[\]]+\] "
    r"(?:Segment \d+ of playlist \d+ failed too many times, skipping"
    r"|Failed to open fragment of playlist"
    r"|Stream ends prematurely at \d+, should be \d+)"
)


class PartLost(RuntimeError):
    """A part of the media is missing. The reason never copies text with URLs or paths."""

    def __init__(self, cause: str) -> None:
        self.cause = cause
        super().__init__(
            f"A part of the media could not be downloaded ({cause}). "
            "Try again later or choose a lower quality."
        )


class PartMonitor:
    """Follow the output of one yt-dlp run in verbose mode."""

    def __init__(self) -> None:
        self._in_parts = False
        self.lost: PartLost | None = None
        """Why yt-dlp stopped, if it was because of a part."""

    def add(self, line: str) -> None:
        """Read one line. Raise PartLost if FFmpeg continues without a part."""
        if _SKIPPED.search(line):
            raise PartLost("FFmpeg skipped it or received it incomplete")
        if _DOWNLOADER.match(line):
            # The next track can be a single file, whose failures are not of a part.
            self._in_parts = False
        elif _PARTS.match(line):
            self._in_parts = True
        elif self._in_parts and (_GIVEN_UP.match(line) or _EMPTY.match(line)):
            status = _HTTP_ERROR.search(line)
            self.lost = PartLost(
                f"HTTP error {status.group(1)}" if status else "its data did not arrive completely"
            )


class TrackMonitor:
    """Follow one yt-dlp run in verbose mode to know which finished tracks can be reused.

    FFmpeg writes that it lost a part before yt-dlp starts the next step. Until that step is
    read, there can be unread output about the track, although its file is already finished.
    """

    def __init__(self) -> None:
        self._current: str | None = None
        self.confirmed: set[str] = set()
        """File names of the tracks after which yt-dlp continued with the next step."""

    def add(self, line: str) -> None:
        """Read one line."""
        destination = _DESTINATION.match(line)
        # The first line of each track: some failures end it before it has a destination.
        if destination or _DOWNLOADER.match(line) or line.startswith(_MERGER):
            # Windows paths also accept the separator of the other systems.
            name = PureWindowsPath(destination.group(1)).name if destination else None
            if self._current and self._current != name:
                self.confirmed.add(self._current)
            self._current = name
