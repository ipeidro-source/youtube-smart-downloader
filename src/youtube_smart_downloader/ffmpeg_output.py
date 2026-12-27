"""Find why FFmpeg failed in its output, without private paths or media URLs."""

from __future__ import annotations

import re
from pathlib import Path

LOG_LEVEL = "repeat+level+info"
"""FFmpeg option that marks each line with its level, such as [error]."""

_MAX_REASONS = 3
_CONTEXT = re.compile(r"\[[^\[\]]+ @ (?:0x)?[0-9a-fA-F]+\]\s*")
_LEVEL = re.compile(r"\[(?:panic|fatal|error|warning|info)\]\s*")
_ERROR = re.compile(
    r"^(?:\[debug\] )?(?:\[[^\[\]]+ @ [^\[\]]+\]\s*)*\[(?:panic|fatal|error)\]\s*\S"
)
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.IGNORECASE)
# A path can contain spaces, so nothing after the start of an absolute one is kept.
_ABSOLUTE_PATH = re.compile(r"(?<!\w)(?:[A-Za-z]:[\\/]|\\\\|/(?=\w)).*")


def clean(text: str, workdir: Path) -> str:
    """Remove log marks, URLs and folders. Files of the work folder keep their name."""
    text = _LEVEL.sub("", _CONTEXT.sub("", text.removeprefix("[debug] ")))
    for folder in {str(workdir), workdir.as_posix()}:
        text = re.sub(re.escape(folder) + r"[\\/]*", "", text, flags=re.IGNORECASE)
    text = _URL.sub("<URL>", text).replace("file:", "")
    return _ABSOLUTE_PATH.sub("<path>", text).strip()


class ErrorCollector:
    """Keep the first errors of the last FFmpeg run found in the output."""

    def __init__(self, workdir: Path) -> None:
        self.workdir = workdir
        self.reasons: list[str] = []

    def add(self, line: str) -> None:
        """Read one output line of yt-dlp in verbose mode, or of FFmpeg itself."""
        if line.startswith("[debug] ffmpeg command line:"):
            self.reasons.clear()
        elif len(self.reasons) < _MAX_REASONS and _ERROR.match(line):
            reason = clean(line, self.workdir).rstrip(".")
            if reason and reason != "Conversion failed!" and reason not in self.reasons:
                self.reasons.append(reason)

    def explain(self, error: str) -> str:
        """Return the error, cleaned and after the reasons if there are any."""
        error = clean(error, self.workdir)
        if not self.reasons:
            return error
        return f"FFmpeg could not process the media: {'; '.join(self.reasons)}. Details: {error}"
