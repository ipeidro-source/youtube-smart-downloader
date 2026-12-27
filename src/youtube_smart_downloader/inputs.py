"""Pure YouTube input classification and reviewed TXT imports."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import parse_qs, urlparse

from .core import valid_youtube_url
from .requests import DownloadRequest, parse_time_range


@dataclass(frozen=True)
class YouTubeInput:
    """Kind of a YouTube link, with a canonical URL for each possible meaning."""

    kind: Literal["video", "playlist", "ambiguous"]
    video_url: str = ""
    playlist_url: str = ""

    @property
    def video_id(self) -> str:
        """Identifier of the video, or an empty text for a playlist."""
        return self.video_url.rpartition("v=")[2]


def classify_url(url: str) -> YouTubeInput:
    """Identify the video or playlist of a link. Raise ValueError if it has none."""
    if not valid_youtube_url(url):
        raise ValueError("Enter a YouTube video or playlist HTTP(S) link")
    parsed = urlparse(url.strip())
    query = parse_qs(parsed.query)
    parts = parsed.path.strip("/").split("/")
    video_id = ""
    if parsed.hostname == "youtu.be" and len(parts) == 1:
        video_id = parts[0]
    elif parts == ["watch"]:
        video_id = query.get("v", [""])[0]
    elif len(parts) == 2 and parts[0] in {"shorts", "live", "embed"}:
        video_id = parts[1]
    list_id = query.get("list", [""])[0]
    if video_id and not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        raise ValueError("The video identifier is invalid")
    if list_id and not re.fullmatch(r"[a-zA-Z0-9_-]+", list_id):
        raise ValueError("The playlist identifier is invalid")
    if not video_id and not (parts == ["playlist"] and list_id):
        raise ValueError("This link does not identify a supported video or playlist")
    return YouTubeInput(
        kind="ambiguous" if video_id and list_id else "video" if video_id else "playlist",
        video_url="https://www.youtube.com/watch?v=" + video_id if video_id else "",
        playlist_url="https://www.youtube.com/playlist?list=" + list_id if list_id else "",
    )


@dataclass
class TextImport:
    """Valid requests of a text file, and the lines that were left out."""

    links: list[str] = field(default_factory=list)
    requests: list[DownloadRequest] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)


def parse_text_links(text: str) -> TextImport:
    """Read one link per line, optionally followed by its start and end times."""
    result = TextImport()
    seen: dict[DownloadRequest, int] = {}
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(("#", ";", "]")):
            continue
        try:
            columns = [column.strip() for column in line.split(";")]
            if len(columns) not in {1, 3}:
                raise ValueError("Expected URL or URL;start;end")
            source = classify_url(columns[0])
            if source.kind != "video":
                raise ValueError("TXT imports accept individual video links only")
            request = DownloadRequest(
                source.video_url, parse_time_range(*columns[1:]) if len(columns) == 3 else None
            )
        except ValueError as exc:
            result.issues.append(f"Line {number}: {exc}: {line}")
            continue
        if request in seen:
            result.duplicates.append(f"Line {number}: same video as line {seen[request]}")
        else:
            seen[request] = number
            result.links.append(source.video_url)
            result.requests.append(request)
    return result
