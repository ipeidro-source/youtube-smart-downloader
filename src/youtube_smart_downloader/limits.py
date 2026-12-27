"""Waits that the user can configure, and recognition of the limits of YouTube."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class WaitSetting:
    """Default and range of a wait, in whole seconds."""

    default: int
    minimum: int
    maximum: int

    def valid(self, value: object) -> bool:
        """Check a stored or typed value. A boolean is not a number of seconds."""
        return type(value) is int and self.minimum <= value <= self.maximum


RETRY_WAIT = WaitSetting(default=60, minimum=10, maximum=3600)
"""Wait before repeating a request that YouTube limited."""

VIDEO_PAUSE = WaitSetting(default=10, minimum=0, maximum=600)
"""Pause between the videos of a queue. 0 disables it."""

LIMIT_RETRIES = 1
"""Attempts after a limit. It protects the user: more of them can extend the block."""

FRAGMENT_RETRY_SECONDS = 1
"""Time between the attempts of yt-dlp for a fragment. It lets the application stop them."""

_TOO_MANY_REQUESTS = re.compile(r"\bHTTP Error 429\b", re.IGNORECASE)
_HTTP_ERROR = re.compile(r"\bHTTP Error (\d{3})\b", re.IGNORECASE)
TOO_MANY_REQUESTS = "too many requests, HTTP 429"
_BLOCKS = (
    # YouTube writes a typographic apostrophe, and yt-dlp can replace it.
    (re.compile(r"confirm you.{1,3}re not a bot", re.IGNORECASE), "it asks for a bot check"),
    (re.compile(r"captcha challenge", re.IGNORECASE), "it asks for a bot check"),
    (re.compile(r"rate-limited by YouTube", re.IGNORECASE), "it has limited this session"),
    (_TOO_MANY_REQUESTS, TOO_MANY_REQUESTS),
)


class YouTubeBlocked(RuntimeError):
    """YouTube rejects the requests of the user, whatever the video is."""

    def __init__(self, reason: str) -> None:
        super().__init__(
            f"YouTube is rejecting requests from this computer for now ({reason}). Try again later."
        )
        self.reason = reason


def too_many_requests(text: str) -> bool:
    """True when the output of yt-dlp reports HTTP 429."""
    return _TOO_MANY_REQUESTS.search(text) is not None


def block_reason(error: str) -> str:
    """Return why YouTube blocks every request, or an empty text for any other error."""
    return next((reason for pattern, reason in _BLOCKS if pattern.search(error)), "")


def subtitle_failure(output: str) -> str:
    """Explain a failed subtitle download without URLs or paths."""
    if too_many_requests(output):
        return TOO_MANY_REQUESTS
    match = _HTTP_ERROR.search(output)
    return f"HTTP error {match.group(1)}" if match else "the download failed"
