"""Offline integration: real yt-dlp + FFmpeg + ffprobe, synthetic media over loopback."""

import functools
import json
import re
import shutil
import subprocess
import threading
import time
from array import array
from collections.abc import Callable, Iterator
from dataclasses import replace
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import pairwise
from pathlib import Path
from typing import Any, BinaryIO
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import (
    AUDIO,
    BEST_AUDIO,
    COMPATIBLE_AUDIO,
    SUBTITLES,
    VIDEO,
    Preferences,
)
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.media_parts import PartLost
from youtube_smart_downloader.requests import DownloadRequest, TimeRange

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in ("yt-dlp", "ffmpeg", "ffprobe")),
    reason="Requires external tools; tests never install tools or query YouTube",
)
URL = "https://www.youtube.com/watch?v=abcdefghijk"

# Metadata, its file, and the name and first byte of each request.
Media = tuple[dict[str, Any], Path, list[tuple[str, int]]]


@pytest.fixture
def stalled_files() -> set[str]:
    """Names of files whose requests never complete, so a test can cancel them."""
    return set()


@pytest.fixture
def limited_files() -> dict[str, int]:
    """How many more requests of each file are answered with HTTP 429."""
    return {}


@pytest.fixture
def rejected_files() -> set[str]:
    """Names of files whose requests are always answered with HTTP 416."""
    return set()


@pytest.fixture
def missing_files() -> dict[str, int]:
    """How many more requests of each file are answered with HTTP 404."""
    return {}


@pytest.fixture
def cut_files() -> set[str]:
    """Names of files that the server cuts at a third of their size."""
    return set()


@pytest.fixture
def short_files() -> set[str]:
    """Names of files whose `short-` version is sent instead."""
    return set()


@pytest.fixture
def media(
    tmp_path: Path,
    stalled_files: set[str],
    limited_files: dict[str, int],
    rejected_files: set[str],
    missing_files: dict[str, int],
    cut_files: set[str],
    short_files: set[str],
) -> Iterator[Media]:
    def ffmpeg(arguments: list[str]) -> None:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", *arguments], check=True, capture_output=True, timeout=30
        )

    ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=24",
            "-t",
            "3",
            "-an",
            "-c:v",
            "libx264",
            "-g",
            "12",
            "-preset",
            "ultrafast",
            str(tmp_path / "video.mp4"),
        ]
    )
    for language, frequency in (("es", "440"), ("en", "880")):
        ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={frequency}",
                "-t",
                "3",
                "-c:a",
                "aac",
                str(tmp_path / f"{language}.m4a"),
            ]
        )

    for language in ("es", "en"):
        (tmp_path / f"{language}.srt").write_text(
            "1\n00:00:00,100 --> 00:00:00,500\nBEFORE\n\n"
            "2\n00:00:00,500 --> 00:00:01,500\nCROSSING\n\n"
            "3\n00:00:01,500 --> 00:00:01,800\n" + language + " INSIDE\n\n"
            "4\n00:00:02,500 --> 00:00:02,900\nAFTER\n",
            encoding="utf-8",
        )

    # Every file that `use_parts` can create.
    served_parts = {
        f"{track}-{name}"
        for track in ("v", "es")
        for name in ("hls.m3u8", "dash.mpd", "init.m4s")
        + tuple(f"part{number}.{suffix}" for number in range(1, 5) for suffix in ("ts", "m4s"))
    }
    closing = threading.Event()
    requests: list[tuple[str, int]] = []

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self) -> None:
            path = tmp_path / self.path.lstrip("/")
            if (
                path.name
                not in {"video.mp4", "es.m4a", "en.m4a", "es.srt", "en.srt", "hls.m3u8", "hls0.ts"}
                | {"es.webm", "en.webm"}
                | {"subtitle.m3u8", "part0.vtt", "part1.vtt"}
                | {"parts.m3u8", "parts0.ts", "parts1.ts", "parts2.ts"}
                | served_parts
                or path.parent != tmp_path
            ):
                requests.append((path.name, 0))
                self.send_error(404)
                return
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            start = int(match.group(1)) if match else 0
            requests.append((path.name, start))
            if missing_files.get(path.name):
                missing_files[path.name] -= 1
                self.send_error(404)
                return
            if limited_files.get(path.name):
                limited_files[path.name] -= 1
                self.send_error(429)
                return
            if path.name in short_files:
                path = path.with_name(f"short-{path.name}")
            size = path.stat().st_size
            if path.name in rejected_files or (match and start >= size):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(int(match.group(2)), size - 1) if match and match.group(2) else size - 1
            self.send_response(206 if match else 200)
            self.send_header("Content-Length", str(end + 1 - start))
            self.send_header("Accept-Ranges", "bytes")
            if match:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with path.open("rb") as stream:
                stream.seek(start)
                try:
                    if path.name in stalled_files:
                        # yt-dlp repeats a request without data. If the rest was sent then, a test
                        # that reads the output late would find the file already finished.
                        if not start:
                            self.send_incomplete(stream, size)
                        closing.wait(30)
                        return
                    length = end + 1 - start
                    self.wfile.write(stream.read(length // 3 if path.name in cut_files else length))
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

        def send_incomplete(self, stream: BinaryIO, size: int) -> None:
            """Send half of the file, then a little at a time, and never the last quarter."""
            self.wfile.write(stream.read(size // 2))
            while stream.tell() < size * 3 // 4 and not closing.wait(0.05):
                self.wfile.write(stream.read(512))

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(tmp_path))
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    info = {
        "id": "abcdefghijk",
        "title": "Local sample",
        "duration": 3,
        "extractor": "youtube",
        "extractor_key": "Youtube",
        # When a download fails, yt-dlp tries this address: it must not be a real one.
        "webpage_url": base + "/watch",
        "formats": [
            {
                "format_id": "v",
                "url": base + "/video.mp4",
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "none",
                "height": 180,
                "protocol": "http",
            },
            *[
                {
                    "format_id": lang,
                    "url": base + f"/{lang}.m4a",
                    "ext": "m4a",
                    "vcodec": "none",
                    "acodec": "mp4a",
                    "language": lang,
                    "abr": 128,
                    "protocol": "http",
                }
                for lang in ("es", "en")
            ],
        ],
    }
    info_path = tmp_path / "fixture.info.json"
    info_path.write_text(json.dumps(info), encoding="utf-8")
    try:
        yield info, info_path, requests
    finally:
        closing.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def local_engine(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    *,
    progress: Mock | None = None,
    small_reads: bool = False,
) -> DownloadEngine:
    info, _info_path, _requests = media
    engine = DownloadEngine(Mock(), progress or Mock())
    monkeypatch.setattr(engine, "missing_tools", lambda: [])
    monkeypatch.setattr(engine, "_metadata", lambda *args, **kwargs: info)
    if small_reads:
        # Frequent progress, without waiting for a large block that the server never completes.
        original_run = engine._run

        def run(arguments: list[str], **kwargs: Any) -> str:
            return original_run(
                ["--buffer-size", "1024", "--no-resize-buffer", *arguments], **kwargs
            )

        monkeypatch.setattr(engine, "_run", run)
    return engine


def test_real_local_download_selects_only_requested_audio(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    engine = local_engine(monkeypatch, media)
    destination = tmp_path / "output"
    report = engine.download(URL, destination, False, Preferences(container="mp4", language="es"))
    assert report["downloaded"], report
    assert Path(report["directory"]) == destination / "Local sample"
    assert report["items"][0]["audio_format"] == "es"
    output = Path(report["items"][0]["output"])
    engine._verify_media(output, 3)

    # Decode and compare the actual audio to the requested synthetic Spanish source.
    def pcm(path: Path) -> bytes:
        return subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-f", "s16le", "-"],
            check=True,
            capture_output=True,
            timeout=15,
        ).stdout

    assert pcm(output) == pcm(tmp_path / "es.m4a")
    assert pcm(output) != pcm(tmp_path / "en.m4a")
    assert not list((Path(report["directory"]) / ".ytsd-work").iterdir())
    again = local_engine(monkeypatch, media).download(
        URL,
        destination,
        False,
        Preferences(
            container="mp4",
        ),
    )
    assert len(again["archived"]) == 1 and not again["downloaded"]


@pytest.mark.parametrize("content", [VIDEO, AUDIO, SUBTITLES])
def test_real_long_title_is_published_on_every_system(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, content: str
) -> None:
    """100 characters are 300 bytes, and Linux and macOS only admit 255 in a name."""
    title = "日本語の長い題名" * 13
    media[0]["title"] = title
    add_subtitles(media)
    prefs = Preferences(
        content=content,
        audio_languages=("es",),
        subtitle_languages=("es",),
        video_pause_seconds=0,
    )
    source = DownloadRequest(URL, TimeRange(1, 2))
    requests = {"video": URL, "fragment": source, "list": [source]}
    for name, request in requests.items():
        engine = local_engine(monkeypatch, media)
        report = engine.download(request, tmp_path / name, False, prefs, batch_name=title)  # type: ignore[arg-type]
        assert report["downloaded"] and not report["failed"], report
        item = report["items"][0]
        files = item.get("audio_files") or item.get("subtitle_files") or [item]
        output = Path(files[0]["output"])
        assert output.stat().st_size and "[abcdefghijk]" in output.name
        assert output.parent.name.startswith("日本語の長い題名")
        assert ("[1-2s]" in output.name) is (name != "video")
        assert output.name.startswith("001 - ") is (name == "list")


def cancel_download(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    stalled_files: set[str],
    destination: Path,
    name: str = "video.mp4",
    pattern: str = "*.part",
) -> Path:
    """Cancel while a file is incomplete and return its partial file.

    The application can read the output late, when yt-dlp is already in the next track. So it
    is cancelled only after the application has read that the track of that file began.
    """
    stalled_files.add(name)
    engine = local_engine(monkeypatch, media, small_reads=True)
    work = destination / "Local sample/.ytsd-work"
    run = engine.runner.run
    announcement = "[download] Destination: "
    track = ""

    def followed_run(command: list[str], **kwargs: Any) -> str:
        on_line = kwargs["on_line"]

        def follow(line: str) -> None:
            nonlocal track
            if line.startswith(announcement):
                track = Path(line.removeprefix(announcement)).name
            on_line(line)

        return run(command, **{**kwargs, "on_line": follow})

    def cancel_after_data(_number: int, _total: int, percentage: str) -> None:
        if (
            track
            and float(percentage.rstrip("%")) >= 30
            and any(
                path.name.startswith(track) and path.stat().st_size > 0
                for path in work.glob(f"*/{pattern}")
            )
        ):
            engine.cancel()

    monkeypatch.setattr(engine.runner, "run", followed_run)
    engine.progress = cancel_after_data
    with pytest.raises(Cancelled):
        engine.download(URL, destination, False, Preferences(container="mp4"))
    stalled_files.clear()
    assert not (destination / "Local sample/.ytsd-video.txt").exists()
    (partial,) = work.glob(f"*/{pattern}")
    return partial


def test_real_cancellation_then_retry(
    monkeypatch: pytest.MonkeyPatch, media: Media, stalled_files: set[str], tmp_path: Path
) -> None:
    destination = tmp_path / "output"
    partial = cancel_download(monkeypatch, media, stalled_files, destination)
    received = partial.stat().st_size
    assert 0 < received < (tmp_path / "video.mp4").stat().st_size
    report = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(container="mp4")
    )
    assert report["downloaded"], report
    assert Path(report["items"][0]["output"]).is_file()
    assert ("video.mp4", received) in media[2], "yt-dlp must request only the remaining bytes"


def starts_of(media: Media, name: str) -> list[int]:
    return [start for requested, start in media[2] if requested == name]


def video_frames(path: Path) -> int:
    command = ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v"]
    command += ["-show_entries", "stream=nb_read_frames", "-of", "json", str(path)]
    output = subprocess.run(command, check=True, capture_output=True, timeout=15).stdout
    return int(json.loads(output)["streams"][0]["nb_read_frames"])


VIDEO_FRAMES = 72
EXTRA_BYTES = 5000


@pytest.mark.parametrize(
    ("name", "pattern"), [("video.mp4", "*.fv.mp4.part"), ("es.m4a", "*.fes.m4a.part")]
)
@pytest.mark.parametrize("block", [None, 10_000])
@pytest.mark.parametrize("too_large", [False, True])
def test_real_retry_recovers_a_rejected_partial_file(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    stalled_files: set[str],
    tmp_path: Path,
    name: str,
    pattern: str,
    block: int | None,
    too_large: bool,
) -> None:
    destination = tmp_path / "output"
    partial = cancel_download(monkeypatch, media, stalled_files, destination, name, pattern)
    if block:
        for media_format in media[0]["formats"]:
            media_format["downloader_options"] = {"http_chunk_size": block}
    source = tmp_path / name
    size = source.stat().st_size
    partial.write_bytes(source.read_bytes() + b"x" * (EXTRA_BYTES if too_large else 0))
    media[2].clear()
    report = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(container="mp4")
    )
    assert report["downloaded"], report["failed"]
    assert video_frames(Path(report["items"][0]["output"])) == VIDEO_FRAMES
    starts = starts_of(media, name)
    if too_large:
        assert starts.count(0) == 1, "The file must be downloaded again only once"
    else:
        assert set(starts) == {size, size - 1}, "Only the end of the file must be requested"
        assert starts.count(size - 1) == 1
    if name == "es.m4a":
        assert not starts_of(media, "video.mp4"), "The finished video must be kept"


@pytest.mark.parametrize("complete", [False, True])
def test_real_permanent_range_rejection_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    stalled_files: set[str],
    rejected_files: set[str],
    tmp_path: Path,
    complete: bool,
) -> None:
    destination = tmp_path / "output"
    if complete:
        partial = cancel_download(monkeypatch, media, stalled_files, destination)
        shutil.copyfile(tmp_path / "video.mp4", partial)
    rejected_files.add("video.mp4")
    media[2].clear()
    report = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(container="mp4")
    )
    assert "HTTP Error 416" in report["failed"][0] and not report["downloaded"]
    # yt-dlp makes two requests in each run: complete, without its end, and from the beginning.
    assert len(starts_of(media, "video.mp4")) == (6 if complete else 2)


def test_probe_rejects_audio_only_output(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    engine = DownloadEngine(Mock(), Mock())
    with pytest.raises(RuntimeError, match="exactly 1"):
        engine._verify_media(tmp_path / "es.m4a", 3)


@pytest.mark.parametrize("time_range", [TimeRange(1, 2), TimeRange(1), TimeRange(0, 2)])
def test_real_local_time_ranges(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, time_range: TimeRange
) -> None:
    engine = local_engine(monkeypatch, media)
    report = engine.download(
        DownloadRequest(URL, time_range),
        tmp_path / "clips",
        False,
        Preferences(container="mp4", language="es"),
    )
    assert report["downloaded"], report
    item = report["items"][0]
    assert item["audio_format"] == "es"
    output = Path(item["output"])
    probe = json.loads(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(output)],
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout
    )
    assert abs(float(probe["format"]["duration"]) - time_range.duration(3)) < 0.6
    assert sorted(s["codec_type"] for s in probe["streams"]) == ["audio", "video"]
    # Decode the actual output to catch malformed packets or an unplayable cut.
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"],
        check=True,
        capture_output=True,
        timeout=15,
    )
    pcm = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(output),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "8000",
            "-f",
            "s16le",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=15,
    ).stdout
    samples = array("h", pcm)
    crossings = sum(a <= 0 < b for a, b in pairwise(samples))
    frequency = crossings / (len(samples) / 8000)
    assert 430 < frequency < 450, "The clip must contain Spanish 440Hz, not English 880Hz"
    archive = Path(report["directory"]) / ".ytsd-video.txt"
    assert archive.read_text() == f"youtube abcdefghijk {time_range.key}\n"


def add_subtitles(media: Media) -> None:
    info = media[0]
    base = info["formats"][0]["url"].rsplit("/", 1)[0]
    info["subtitles"] = {
        lang: [{"url": base + f"/{lang}.srt", "ext": "srt"}] for lang in ("es", "en")
    }


def probe(path: Path) -> Any:
    return json.loads(
        subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
            check=True,
            capture_output=True,
            timeout=15,
        ).stdout
    )


@pytest.mark.parametrize(
    "languages,preferred,extension",
    [
        (("es", "en"), "mp4", "mp4"),
        (("es", "en"), "mkv", "mkv"),
        (("es",), "mp4", "mp4"),
        (("es", "fr"), "mp4", "mp4"),
        (("es",), "mkv", "mkv"),
    ],
)
def test_real_embedded_tracks(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    tmp_path: Path,
    languages: tuple[str, ...],
    preferred: str,
    extension: str,
) -> None:
    add_subtitles(media)
    engine = local_engine(monkeypatch, media)
    prefs = Preferences(
        audio_languages=languages,
        subtitle_languages=("es", "en", "fr"),
        default_audio=languages[-1],
        container=preferred,
    )
    report = engine.download(URL, tmp_path / "result", False, prefs)
    assert report["downloaded"], report
    item = report["items"][0]
    output = Path(item["output"])
    assert output.suffix == "." + extension
    streams = probe(output)["streams"]
    audio = [x for x in streams if x["codec_type"] == "audio"]
    subs = [x for x in streams if x["codec_type"] == "subtitle"]
    assert len(audio) == (2 if "en" in languages else 1)
    assert len(subs) == 2
    assert [i for i, x in enumerate(audio) if x["disposition"]["default"]] == [
        1 if "en" in languages else 0
    ]
    assert not any(x["disposition"]["forced"] for x in subs)
    if extension == "mkv":
        assert not any(x["disposition"]["default"] for x in subs)
    assert [x["tags"]["language"] for x in audio] == (
        ["spa", "eng"] if "en" in languages else ["spa"]
    )
    assert item["missing_subtitles"] == ["fr"]
    if "fr" in languages:
        assert item["missing_audio"] == ["fr"]
    # Compare decoded audio, allowing the container's final packet padding.
    for index, language in enumerate(("es", "en")[: len(audio)]):

        def pcm(path: Path, mapping: str) -> bytes:
            return subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(path), "-map", mapping, "-f", "s16le", "-"],
                check=True,
                capture_output=True,
                timeout=15,
            ).stdout

        actual = pcm(output, f"0:a:{index}")
        expected = pcm(tmp_path / f"{language}.m4a", "0:a:0")
        # Remuxing AAC through Matroska can change priming/padding metadata.
        # Compare the signal itself, independently of those boundary samples.
        for decoded in (actual, expected):
            samples = array("h", decoded)[22050:110250]
            frequency = sum(a <= 0 < b for a, b in pairwise(samples)) / (len(samples) / 44100)
            assert abs(frequency - (440 if language == "es" else 880)) < 2
    for index, language in enumerate(("es", "en")):
        text = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(output), "-map", f"0:s:{index}", "-f", "srt", "-"],
            check=True,
            capture_output=True,
            timeout=15,
        ).stdout.decode()
        assert language + " INSIDE" in text
    assert not list(Path(report["directory"]).glob("*.srt"))
    assert not list((Path(report["directory"]) / ".ytsd-work").iterdir())
    repeated = engine.download(
        URL, tmp_path / "result", False, Preferences(audio_languages=("en",))
    )
    assert repeated["archived"]


@pytest.mark.parametrize("container", ["mp4", "mkv"])
def test_real_clip_embedded_subtitle_timing(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, container: str
) -> None:
    add_subtitles(media)
    engine = local_engine(monkeypatch, media)
    prefs = Preferences(
        audio_languages=("es", "en"),
        subtitle_languages=("es",),
        container=container,
    )
    report = engine.download(DownloadRequest(URL, TimeRange(1, 2)), tmp_path / "clip", False, prefs)
    assert report["downloaded"], report
    output = report["items"][0]["output"]
    text = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", output, "-map", "0:s:0", "-f", "srt", "-"],
        check=True,
        capture_output=True,
        timeout=15,
    ).stdout.decode()
    assert "BEFORE" not in text and "AFTER" not in text
    assert "CROSSING" in text and "es INSIDE" in text
    assert "00:00:00,500 --> 00:00:00,800" in text
    assert abs(float(probe(output)["format"]["duration"]) - 1) < 0.2


@pytest.mark.parametrize("container", ["mp4", "mkv"])
def test_real_clip_without_subtitle_cues(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, container: str
) -> None:
    add_subtitles(media)
    # No cues overlap this interval.
    (tmp_path / "es.srt").write_text("1\n00:00:00,100 --> 00:00:00,500\nBEFORE\n", encoding="utf-8")
    report = local_engine(monkeypatch, media).download(
        DownloadRequest(URL, TimeRange(2, 3)),
        tmp_path / "empty",
        False,
        Preferences(audio_languages=("es",), subtitle_languages=("es",), container=container),
    )
    assert report["downloaded"], report["failed"]


ALWAYS = 1000


def requests_of(media: Media, name: str) -> int:
    return sum(requested == name for requested, _start in media[2])


def subtitle_languages(path: str) -> list[str]:
    streams = probe(Path(path))["streams"]
    return [x["tags"]["title"] for x in streams if x["codec_type"] == "subtitle"]


@pytest.mark.parametrize("clip", [False, True])
def test_real_temporary_subtitle_limit_keeps_every_track(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    clip: bool,
) -> None:
    add_subtitles(media)
    limited_files["es.srt"] = 1
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(audio_languages=("es",), subtitle_languages=("es", "en"))
    source = DownloadRequest(URL, TimeRange(0, 2)) if clip else URL
    report = engine.download(source, tmp_path / "limit", False, prefs)
    assert report["downloaded"] and not report["incomplete"], report["failed"]
    assert subtitle_languages(report["items"][0]["output"]) == ["es", "en"]
    assert [call.args[0] for call in wait.call_args_list] == [prefs.retry_wait_seconds]
    assert requests_of(media, "es.srt") == 2 and requests_of(media, "en.srt") == 1
    assert not requests_of(media, "watch")


def test_real_persistent_subtitle_limit_publishes_the_rest(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
) -> None:
    add_subtitles(media)
    media[0]["subtitles"]["fr"] = [
        {**media[0]["subtitles"]["es"][0], "url": media[0]["webpage_url"] + "/missing.srt"}
    ]
    limited_files["es.srt"] = ALWAYS
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(audio_languages=("es",), subtitle_languages=("es", "fr", "en"))
    report = engine.download(URL, tmp_path / "limit", False, prefs)
    assert report["downloaded"], report["failed"]
    item = report["items"][0]
    assert subtitle_languages(item["output"]) == ["en"]
    assert item["failed_subtitles"] == [
        {"language": "es", "reason": "too many requests, HTTP 429"},
        {"language": "fr", "reason": "HTTP error 404"},
    ]
    assert [x["language"] for x in item["included_subtitles"]] == ["en"]
    assert len(report["incomplete"]) == 1
    assert "WARNING: Local sample: published without subtitles" in str(
        mocked_status(engine).call_args_list
    )
    assert wait.call_count == 1 and requests_of(media, "es.srt") == 2
    assert not requests_of(media, "watch")
    assert (Path(report["directory"]) / ".ytsd-video.txt").exists()


def test_real_retry_with_an_existing_file_requests_only_the_missing_subtitle(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
) -> None:
    add_subtitles(media)
    limited_files["es.srt"] = ALWAYS
    prefs = Preferences(
        audio_languages=("es",), subtitle_languages=("es", "en"), playlist_subfolder=False
    )
    folder = tmp_path / "existing"
    folder.mkdir()
    existing = folder / "Local sample [abcdefghijk].mkv"
    existing.write_bytes(b"user file")

    def download() -> Any:
        engine = local_engine(monkeypatch, media)
        monkeypatch.setattr(engine, "_wait", Mock())
        return engine.download(URL, folder, False, prefs)

    assert "already exists" in download()["failed"][0]
    assert existing.read_bytes() == b"user file"
    existing.rename(tmp_path / "moved.mkv")
    media[2].clear()
    report = download()
    assert report["downloaded"], report["failed"]
    assert len(report["incomplete"]) == 1
    assert subtitle_languages(report["items"][0]["output"]) == ["en"]
    assert {name for name, _start in media[2]} == {"es.srt"}


def test_real_subtitle_that_cannot_be_converted_fails_and_retains_work(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitles(media)
    subtitle = media[0]["subtitles"]["es"][0]
    good = dict(subtitle)
    # The server sends a video where the metadata promises WebVTT.
    subtitle.update(url=subtitle["url"].replace("es.srt", "es.m4a"), ext="vtt")
    prefs = Preferences(audio_languages=("es", "en"), subtitle_languages=("es",))
    destination = tmp_path / "retry"
    report = local_engine(monkeypatch, media).download(URL, destination, False, prefs)
    assert "Subtitle conversion failed: es" in report["failed"][0]
    folder = Path(report["directory"])
    assert not (folder / ".ytsd-video.txt").exists()
    assert not list(folder.glob("*.mkv"))
    video_requests = requests_of(media, "video.mp4")
    subtitle.update(good)
    report = local_engine(monkeypatch, media).download(URL, destination, False, prefs)
    assert report["downloaded"], report["failed"]
    assert requests_of(media, "video.mp4") == video_requests


@pytest.mark.parametrize("limited", ["video.mp4", "es.m4a"])
@pytest.mark.parametrize("times", [1, ALWAYS])
def test_real_media_limit_is_retried_without_a_new_extraction(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    limited: str,
    times: int,
) -> None:
    limited_files[limited] = times
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(audio_languages=("es",))
    report = engine.download(URL, tmp_path / "limit", False, prefs)
    assert wait.call_count == 1
    assert requests_of(media, limited) == 2
    assert not requests_of(media, "watch")
    if times == 1:
        assert report["downloaded"], report["failed"]
    else:
        assert "YouTube is rejecting requests" in report["failed"][0]
    if limited == "es.m4a":
        # The video was already complete, so the second attempt does not request it.
        assert requests_of(media, "video.mp4") == 1


@pytest.mark.parametrize("times", [1, ALWAYS])
def test_real_limit_of_a_fragment_is_retried_only_after_the_wait(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    times: int,
) -> None:
    media[0]["formats"][0] = add_hls(media, tmp_path)
    media[0]["formats"].pop()
    limited_files["hls0.ts"] = times
    # Another failure after a temporary limit must keep its own reason.
    media[0]["formats"][1]["url"] += ".missing"
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(audio_languages=("es",))
    report = engine.download(URL, tmp_path / "limit", False, prefs)
    assert wait.call_count == 1
    assert requests_of(media, "hls0.ts") == 2
    if times == 1:
        assert "HTTP Error 404" in report["failed"][0]
        assert not report["error"]
    else:
        assert "YouTube is rejecting requests" in report["failed"][0]


def test_real_subtitle_limit_starts_again_in_the_next_video(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
) -> None:
    add_subtitles(media)
    limited_files["es.srt"] = ALWAYS
    limited_files["en.srt"] = ALWAYS
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(
        audio_languages=("es",), subtitle_languages=("es", "en"), video_pause_seconds=0
    )
    queue = [DownloadRequest(URL, TimeRange(0, 2)), DownloadRequest(URL, TimeRange(1, 3))]
    report = engine.download(queue, tmp_path / "limit", False, prefs)
    assert len(report["downloaded"]) == len(report["incomplete"]) == 2, report["failed"]
    # In each video, only the first subtitle waits and is repeated.
    assert wait.call_count == 2
    assert requests_of(media, "es.srt") == 4 and requests_of(media, "en.srt") == 2


def test_real_cancel_while_waiting_for_a_subtitle_keeps_the_media(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
) -> None:
    add_subtitles(media)
    limited_files["es.srt"] = 1
    prefs = Preferences(audio_languages=("es",), subtitle_languages=("es",))
    engine = local_engine(monkeypatch, media)

    def cancel_in_the_wait(message: str) -> None:
        if message.startswith("YouTube is limiting the subtitles"):
            engine.cancel()

    monkeypatch.setattr(engine, "status", cancel_in_the_wait)
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path / "cancel", False, prefs)
    assert requests_of(media, "es.srt") == 1
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "cancel", False, prefs)
    assert report["downloaded"] and not report["incomplete"], report["failed"]
    assert requests_of(media, "video.mp4") == 1


def add_subtitle_in_fragments(media: Media, folder: Path) -> None:
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:2"]
    for index in range(2):
        name = f"part{index}.vtt"
        lines += ["#EXTINF:1.5,", name]
        (folder / name).write_text(
            "WEBVTT\nX-TIMESTAMP-MAP=MPEGTS:0,LOCAL:00:00:00.000\n\n"
            f"00:00:0{index}.500 --> 00:00:0{index}.900\nPART {index}\n",
            encoding="utf-8",
        )
    (folder / "subtitle.m3u8").write_text(
        "\n".join([*lines, "#EXT-X-ENDLIST", ""]), encoding="utf-8"
    )
    url = media[0]["formats"][0]["url"].replace("video.mp4", "subtitle.m3u8")
    media[0]["automatic_captions"] = {"es": [{"url": url, "ext": "vtt", "protocol": "m3u8_native"}]}


@pytest.mark.parametrize("part", ["part0.vtt", "part1.vtt"])
@pytest.mark.parametrize("times", [0, 1, ALWAYS])
def test_real_limit_of_a_subtitle_in_fragments(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    part: str,
    times: int,
) -> None:
    add_subtitle_in_fragments(media, tmp_path)
    limited_files[part] = times
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    prefs = Preferences(
        audio_languages=("es",), subtitle_languages=("es",), automatic_subtitles=True
    )
    report = engine.download(URL, tmp_path / "limit", False, prefs)
    assert report["downloaded"], report["failed"]
    output = report["items"][0]["output"]
    assert wait.call_count == (1 if times else 0)
    if times == ALWAYS:
        assert requests_of(media, part) == 2
        assert "HTTP 429" in report["incomplete"][0]
        assert subtitle_languages(output) == []
    else:
        assert not report["incomplete"]
        text = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", output, "-map", "0:s:0", "-f", "srt", "-"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
        assert "PART 0" in text and "PART 1" in text


def test_real_subtitle_that_loses_a_fragment_is_not_published_incomplete(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "youtube_smart_downloader.engine.FRAGMENT_RETRY_ARGS", ("--retry-sleep", "fragment:0")
    )
    add_subtitle_in_fragments(media, tmp_path)
    playlist = tmp_path / "subtitle.m3u8"
    playlist.write_text(
        playlist.read_text(encoding="utf-8").replace("part1", "lost"), encoding="utf-8"
    )
    prefs = Preferences(
        audio_languages=("es",), subtitle_languages=("es",), automatic_subtitles=True
    )
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "lost", False, prefs)
    assert report["downloaded"], report["failed"]
    assert len(report["incomplete"]) == 1
    assert subtitle_languages(report["items"][0]["output"]) == []


@pytest.mark.parametrize("times", [1, ALWAYS])
def test_real_media_limit_of_a_time_range(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    times: int,
) -> None:
    # FFmpeg, and not yt-dlp, downloads the time ranges.
    limited_files["video.mp4"] = times
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    source = DownloadRequest(URL, TimeRange(0, 2))
    prefs = Preferences(audio_languages=("es",))
    report = engine.download(source, tmp_path / "limit", False, prefs)
    assert wait.call_count == 1
    if times == 1:
        assert report["downloaded"], report["failed"]
    else:
        assert "YouTube is rejecting requests" in report["failed"][0]


def test_real_media_failure_is_not_extracted_again(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    media[0]["formats"][0]["url"] += ".missing"
    engine = local_engine(monkeypatch, media)
    report = engine.download(URL, tmp_path / "failure", False, Preferences(audio_languages=("es",)))
    assert "HTTP Error 404" in report["failed"][0]
    assert not requests_of(media, "watch")


def test_real_cancel_before_assembly_then_retry(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitles(media)
    engine = local_engine(monkeypatch, media)
    run = engine.runner.run

    def cancel_assembly(command: list[str], **kwargs: Any) -> str:
        if Path(command[0]).stem == "ffmpeg":
            engine.cancel()
        return run(command, **kwargs)

    monkeypatch.setattr(engine.runner, "run", cancel_assembly)
    destination = tmp_path / "cancel-multiple"
    prefs = Preferences(audio_languages=("es", "en"), subtitle_languages=("es",))
    with pytest.raises(Cancelled):
        engine.download(URL, destination, False, prefs)
    assert engine.report and engine.report["state"] == "cancelled"
    assert not list(destination.rglob(".ytsd-video.txt"))
    assert list(destination.rglob("*.mkv"))
    video_requests = sum(name == "video.mp4" for name, _ in media[2])
    report = local_engine(monkeypatch, media).download(URL, destination, False, prefs)
    assert report["downloaded"], report["failed"]
    assert sum(name == "video.mp4" for name, _ in media[2]) == video_requests


@pytest.mark.parametrize("languages", [("es",), ("en", "es")])
def test_real_mp4_converts_incompatible_codecs(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, languages: tuple[str, ...]
) -> None:
    # Serve WebM/Ogg content through the existing fixture URLs.
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=160x120:rate=24",
            "-t",
            "3",
            "-c:v",
            "libvpx",
            "-f",
            "webm",
            str(tmp_path / "video.mp4"),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440",
            "-t",
            "3",
            "-c:a",
            "libvorbis",
            "-f",
            "ogg",
            str(tmp_path / "es.m4a"),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    media[0]["formats"][0].update(vcodec="vp8", ext="webm")
    media[0]["formats"][1].update(acodec="vorbis", ext="ogg")
    report = local_engine(monkeypatch, media).download(
        URL,
        tmp_path / "converted",
        False,
        Preferences(audio_languages=languages, container="mp4"),
    )
    assert report["downloaded"], report["failed"]
    streams = probe(report["items"][0]["output"])["streams"]
    assert [s["codec_name"] for s in streams] == ["h264", *["aac" for _ in languages]]


def add_hls(media: Media, folder: Path) -> dict[str, Any]:
    """Offer the same video also as HLS, with packets that have no timestamps."""
    # FFmpeg can guess the missing timestamps unless the frames are reordered (B-frames).
    command = ["ffmpeg", "-v", "error", "-i", "video.mp4", "-c:v", "libx264", "-bf", "2"]
    command += ["-preset", "ultrafast", "-f", "hls"]
    subprocess.run(
        [*command, "-hls_time", "10", "hls.m3u8"],
        cwd=folder,
        check=True,
        capture_output=True,
        timeout=30,
    )
    segment = folder / "hls0.ts"
    data = bytearray(segment.read_bytes())
    frames = 0
    for packet in range(0, len(data), 188):
        if not data[packet + 1] & 0x40:  # Only the first packet of each frame has timestamps.
            continue
        start = packet + 4
        if data[packet + 3] & 0x20:
            start += 1 + data[start]  # Skip the adaptation field.
        if data[start : start + 3] != b"\0\0\1" or data[start + 3] & 0xF0 != 0xE0:
            continue
        frames += 1
        if frames % 5 == 0:
            data[start + 7] &= 0x3F  # No presentation or decoding timestamps...
            size = data[start + 8]
            data[start + 9 : start + 9 + size] = b"\xff" * size  # ...but padding instead.
    assert frames > 5
    segment.write_bytes(data)
    direct = media[0]["formats"][0]
    direct["tbr"] = 1000
    hls = {
        **direct,
        "format_id": "hls",
        "url": direct["url"].replace("video.mp4", "hls.m3u8"),
        "protocol": "m3u8_native",
        "tbr": 4000,
    }
    media[0]["formats"].append(hls)
    return hls


def use_hls_parts(media: Media, folder: Path) -> None:
    """Offer the video only as HLS, in three valid parts of one second."""
    command = ["ffmpeg", "-v", "error", "-i", "video.mp4", "-c", "copy", "-f", "hls"]
    command += ["-hls_time", "1", "-hls_list_size", "0", "parts.m3u8"]
    subprocess.run(command, cwd=folder, check=True, capture_output=True, timeout=30)
    assert len(list(folder.glob("parts*.ts"))) == 3
    video = media[0]["formats"][0]
    video["url"] = video["url"].replace("video.mp4", "parts.m3u8")
    video["protocol"] = "m3u8_native"


@pytest.mark.parametrize("too_large", [False, True])
def test_real_retry_recovers_one_rejected_part(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    stalled_files: set[str],
    tmp_path: Path,
    too_large: bool,
) -> None:
    use_hls_parts(media, tmp_path)
    destination = tmp_path / "output"
    partial = cancel_download(
        monkeypatch, media, stalled_files, destination, "parts1.ts", "*.part-Frag2.part"
    )
    source = tmp_path / "parts1.ts"
    size = source.stat().st_size
    partial.write_bytes(source.read_bytes() + b"x" * (EXTRA_BYTES if too_large else 0))
    media[2].clear()
    report = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(container="mp4")
    )
    assert report["downloaded"], report["failed"]
    assert video_frames(Path(report["items"][0]["output"])) == VIDEO_FRAMES
    assert not starts_of(media, "parts0.ts"), "The parts already joined must be kept"
    assert starts_of(media, "parts2.ts") == [0]
    starts = starts_of(media, "parts1.ts")
    if too_large:
        assert starts.count(0) == 1
    else:
        assert set(starts) == {size, size - 1} and starts.count(size - 1) == 1


def test_real_permanent_rejection_of_one_part_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    stalled_files: set[str],
    rejected_files: set[str],
    tmp_path: Path,
) -> None:
    use_hls_parts(media, tmp_path)
    destination = tmp_path / "output"
    partial = cancel_download(
        monkeypatch, media, stalled_files, destination, "parts1.ts", "*.part-Frag2.part"
    )
    joined = partial.with_name(partial.name.removesuffix("-Frag2.part"))
    content = joined.read_bytes()
    rejected_files.add("parts1.ts")
    media[2].clear()
    report = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(container="mp4")
    )
    assert "HTTP Error 416" in report["failed"][0] and not report["downloaded"]
    assert "part 2 of the media" in report["failed"][0]
    assert len(starts_of(media, "parts1.ts")) == 6
    assert not starts_of(media, "parts2.ts")
    assert content and joined.read_bytes() == content


def test_real_hls_is_avoided_when_a_direct_format_exists(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_hls(media, tmp_path)
    report = local_engine(monkeypatch, media).download(
        URL, tmp_path / "direct", False, Preferences(audio_languages=("es",))
    )
    assert report["downloaded"], report["failed"]
    assert report["items"][0]["video_format"] == "v"


def mocked_status(engine: DownloadEngine) -> Mock:
    assert isinstance(engine.status, Mock)
    return engine.status


@pytest.mark.parametrize("container", ["mkv", "mp4"])
def test_real_merge_failure_reports_the_ffmpeg_reason(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, container: str
) -> None:
    add_hls(media, tmp_path)["height"] = 360  # Only HLS reaches the best height.
    engine = local_engine(monkeypatch, media)
    report = engine.download(
        URL, tmp_path / "hls", False, Preferences(audio_languages=("es",), container=container)
    )
    assert report["failed"] and not report["downloaded"]
    error = report["items"][0]["error"]
    assert "unknown timestamp" in error
    assert "Conversion failed!" in error
    shown = [str(call.args[0]) for call in mocked_status(engine).call_args_list]
    # Other lines can name the page of the video, which is not a media URL.
    for text in (error, *(line for line in shown if not line.startswith("WARNING:"))):
        assert "://" not in text
    assert str(tmp_path) not in error


def test_real_assembly_failure_has_no_private_paths(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    engine = local_engine(monkeypatch, media)
    run = engine.runner.run

    def damage_input(command: list[str], **kwargs: Any) -> str:
        if Path(command[0]).stem == "ffmpeg":
            Path(command[command.index("-i") + 1]).write_bytes(b"not a video")
        return run(command, **kwargs)

    monkeypatch.setattr(engine.runner, "run", damage_input)
    report = engine.download(URL, tmp_path / "damaged", False, Preferences(audio_languages=("es",)))
    error = report["items"][0]["error"]
    assert error.startswith("FFmpeg could not process the media: ")
    assert "abcdefghijk.mkv" in error
    assert str(tmp_path) not in error


PARTS = 3
RETRIES = 10  # The default of yt-dlp for each part, besides the first attempt.
PART_LOST = "A part of the media could not be downloaded"
CLIP = TimeRange(0, 2)


def use_parts(media: Media, folder: Path, kind: str, track: str = "v") -> str:
    """Offer a track only as HLS or DASH in parts of one second. Return the second part."""
    (media_format,) = (f for f in media[0]["formats"] if f["format_id"] == track)
    base, _, source = media_format["url"].rpartition("/")
    suffix = "ts" if kind == "hls" else "m4s"
    names = [f"{track}-part{number}.{suffix}" for number in range(1, PARTS + 1)]
    command = ["ffmpeg", "-v", "error", "-i", source, "-c", "copy", "-f", kind]
    if kind == "hls":
        playlist = f"{track}-hls.m3u8"
        command += ["-hls_time", "1", "-hls_list_size", "0", "-start_number", "1"]
        command += ["-hls_segment_filename", f"{track}-part%d.ts", playlist]
        media_format["protocol"] = "m3u8_native"
    else:
        playlist = f"{track}-dash.mpd"
        command += ["-seg_duration", "1", "-init_seg_name", f"{track}-init.m4s"]
        command += ["-media_seg_name", f"{track}-part$Number$.m4s", playlist]
        media_format["protocol"] = "http_dash_segments"
    subprocess.run(command, cwd=folder, check=True, capture_output=True, timeout=30)
    # The last audio packets can make one more part.
    names += sorted({path.name for path in folder.glob(f"{track}-part*.{suffix}")} - {*names})
    assert all((folder / name).is_file() for name in names)
    media_format["url"] = f"{base}/{playlist}"
    if kind == "dash":
        files = [f"{track}-init.m4s", *names]
        media_format["fragments"] = [{"url": f"{base}/{name}"} for name in files]
    return names[1]


@pytest.fixture
def no_retry_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "youtube_smart_downloader.core.FRAGMENT_RETRY_ARGS", ("--retry-sleep", "fragment:0")
    )


def assert_part_lost(engine: DownloadEngine, folder: Path) -> None:
    """The only video failed because of a part, and nothing was published or archived."""
    report = engine.report
    assert report and report["failed"] and not report["downloaded"], report
    error = report["items"][0]["error"]
    assert error.startswith(PART_LOST)
    shown = [str(call.args[0]) for call in mocked_status(engine).call_args_list]
    for text in (error, *shown):
        assert "://" not in text
        assert str(folder) not in text
    directory = Path(report["directory"])
    assert not [*directory.glob("*.mkv"), *directory.glob("*.mp4")]
    assert not (directory / ".ytsd-video.txt").exists()


def count_packets(path: str, kind: str) -> int:
    command = ["ffprobe", "-v", "error", "-count_packets", "-select_streams", kind]
    command += ["-show_entries", "stream=nb_read_packets", "-of", "json", path]
    output = subprocess.run(command, check=True, capture_output=True, timeout=15).stdout
    return int(json.loads(output)["streams"][0]["nb_read_packets"])


def packets(path: str) -> tuple[int, int]:
    return count_packets(path, "v"), count_packets(path, "a")


@pytest.mark.usefixtures("no_retry_wait")
@pytest.mark.parametrize("kind", ["hls", "dash"])
@pytest.mark.parametrize("track", ["v", "es"])
@pytest.mark.parametrize("failure", ["missing", "cut"])
def test_real_lost_part_of_a_whole_video_fails_and_is_resumed(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    missing_files: dict[str, int],
    cut_files: set[str],
    tmp_path: Path,
    kind: str,
    track: str,
    failure: str,
) -> None:
    lost = use_parts(media, tmp_path, kind, track)
    prefs = Preferences(audio_languages=("es",))
    whole = local_engine(monkeypatch, media).download(URL, tmp_path / "whole", False, prefs)
    assert whole["downloaded"], whole["failed"]
    if failure == "missing":
        missing_files[lost] = ALWAYS
    else:
        cut_files.add(lost)
    engine = local_engine(monkeypatch, media)
    engine.download(URL, tmp_path / "output", False, prefs)
    assert_part_lost(engine, tmp_path)
    if failure == "missing":
        assert "HTTP error 404" in engine.report["items"][0]["error"]  # type: ignore[index]

    missing_files.clear()
    cut_files.clear()
    media[2].clear()
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "output", False, prefs)
    assert report["downloaded"], report["failed"]
    assert packets(report["items"][0]["output"]) == packets(whole["items"][0]["output"])
    assert requests_of(media, lost) == 1
    first = lost.replace("part2", "part1")
    assert not requests_of(media, first), "The parts already acquired must be kept"
    if track == "es":
        assert not requests_of(media, "video.mp4"), "The finished video must be kept"


@pytest.mark.parametrize("kind", ["hls", "dash"])
@pytest.mark.parametrize("track", ["v", "es"])
@pytest.mark.parametrize("failure", ["missing", "cut"])
def test_real_lost_part_of_a_range_fails_and_is_acquired_again(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    missing_files: dict[str, int],
    cut_files: set[str],
    tmp_path: Path,
    kind: str,
    track: str,
    failure: str,
) -> None:
    lost = use_parts(media, tmp_path, kind, track)
    prefs = Preferences(audio_languages=("es",))
    source = DownloadRequest(URL, CLIP)
    whole = local_engine(monkeypatch, media).download(source, tmp_path / "whole", False, prefs)
    assert whole["downloaded"], whole["failed"]
    if failure == "missing":
        missing_files[lost] = ALWAYS
    else:
        cut_files.add(lost)
    engine = local_engine(monkeypatch, media)
    engine.download(source, tmp_path / "output", False, prefs)
    assert_part_lost(engine, tmp_path)

    missing_files.clear()
    cut_files.clear()
    media[2].clear()
    report = local_engine(monkeypatch, media).download(source, tmp_path / "output", False, prefs)
    assert report["downloaded"], report["failed"]
    assert packets(report["items"][0]["output"]) == packets(whole["items"][0]["output"])
    assert requests_of(media, lost.replace("part2", "part1")), "The range must start again"


@pytest.mark.parametrize(
    "prefs", [Preferences(audio_languages=("es",)), Preferences(container="mp4")]
)
def test_real_range_with_a_lost_part_is_not_reused_if_it_cannot_be_deleted(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, prefs: Preferences
) -> None:
    source = DownloadRequest(URL, CLIP)
    engine = local_engine(monkeypatch, media)
    run = engine._run

    def finish_then_fail(arguments: list[str], **kwargs: Any) -> str:
        run(arguments, **kwargs)
        raise PartLost("test")

    unlink = Path.unlink

    def media_in_use(path: Path, missing_ok: bool = False) -> None:
        if path.name.startswith("abcdefghijk."):
            raise PermissionError
        unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(engine, "_run", finish_then_fail)
    with monkeypatch.context() as locked:
        locked.setattr(Path, "unlink", media_in_use)
        failed = engine.download(source, tmp_path / "output", False, prefs)
    assert failed["failed"] and not failed["downloaded"]
    assert list((tmp_path / "output").rglob("abcdefghijk.m*"))
    media[2].clear()
    report = local_engine(monkeypatch, media).download(source, tmp_path / "output", False, prefs)
    assert report["downloaded"], report["failed"]
    assert requests_of(media, "video.mp4")


@pytest.mark.usefixtures("no_retry_wait")
def test_real_lost_part_does_not_stop_the_queue(
    monkeypatch: pytest.MonkeyPatch, media: Media, missing_files: dict[str, int], tmp_path: Path
) -> None:
    missing_files[use_parts(media, tmp_path, "hls")] = RETRIES + 1
    report = local_engine(monkeypatch, media).download(
        [DownloadRequest(URL), DownloadRequest(URL, CLIP)],
        tmp_path / "queue",
        False,
        Preferences(audio_languages=("es",), video_pause_seconds=0),
    )
    assert [item["status"] for item in report["items"]] == ["failed", "downloaded"], report


@pytest.mark.parametrize("kind", ["hls", "dash"])
@pytest.mark.parametrize("time_range", [None, CLIP])
@pytest.mark.parametrize("times", [1, ALWAYS])
def test_real_limit_of_a_part_is_waited_for_and_leaves_no_gap(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    kind: str,
    time_range: TimeRange | None,
    times: int,
) -> None:
    lost = use_parts(media, tmp_path, kind)
    source = DownloadRequest(URL, time_range)
    prefs = Preferences(audio_languages=("es",))
    whole = local_engine(monkeypatch, media).download(source, tmp_path / "whole", False, prefs)
    limited_files[lost] = times
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    report = engine.download(source, tmp_path / "output", False, prefs)
    assert wait.call_count == 1
    if times == 1:
        assert report["downloaded"], report["failed"]
        assert packets(report["items"][0]["output"]) == packets(whole["items"][0]["output"])
    else:
        assert "YouTube is rejecting requests" in report["failed"][0]


ONLY_SUBTITLES = Preferences(content=SUBTITLES, subtitle_languages=("es", "en"))


def test_real_only_subtitles_of_an_archived_video(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitles(media)
    destination = tmp_path / "only"
    video = local_engine(monkeypatch, media).download(
        URL, destination, False, Preferences(audio_languages=("es",))
    )
    archive = Path(video["directory"]) / ".ytsd-video.txt"
    recorded = archive.read_bytes()
    media[2].clear()
    for track in media[0]["formats"]:
        # yt-dlp would request a part of these formats to test them.
        track["__needs_testing"] = True
    report = local_engine(monkeypatch, media).download(URL, destination, False, ONLY_SUBTITLES)
    assert report["downloaded"], report["failed"]
    assert {name for name, _start in media[2]} == {"es.srt", "en.srt"}
    assert archive.read_bytes() == recorded
    folder = Path(report["directory"])
    for language in ("es", "en"):
        path = folder / f"Local sample [abcdefghijk].{language}.srt"
        assert [x["codec_type"] for x in probe(path)["streams"]] == ["subtitle"]
        assert f"{language} INSIDE" in path.read_text(encoding="utf-8")
    assert not list((folder / ".ytsd-work").iterdir())

    media[2].clear()
    report = local_engine(monkeypatch, media).download(URL, destination, False, ONLY_SUBTITLES)
    assert report["archived"] and not media[2]


def test_real_repeated_list_of_subtitles_makes_no_request(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitles(media)
    destination = tmp_path / "list"
    prefs = replace(ONLY_SUBTITLES, playlist_subfolder=False, video_pause_seconds=0)
    source = [DownloadRequest(URL), DownloadRequest(URL, CLIP)]
    report = local_engine(monkeypatch, media).download(source, destination, False, prefs)
    assert len(report["downloaded"]) == 2, report["failed"]
    saved = list(destination.glob("*.srt"))
    assert len(saved) == 4
    for path in saved:
        path.unlink()
    media[2].clear()
    engine = local_engine(monkeypatch, media)
    inspect = Mock()
    monkeypatch.setattr(engine, "_metadata", inspect)
    report = engine.download(source, destination, False, prefs)
    assert len(report["archived"]) == 2 and not list(destination.glob("*.srt"))
    assert not inspect.called and not media[2]


@pytest.mark.parametrize("contents", [(VIDEO, AUDIO, SUBTITLES), (SUBTITLES, AUDIO, VIDEO)])
def test_real_contents_of_one_source_are_independent(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, contents: tuple[str, ...]
) -> None:
    add_subtitles(media)
    prefs = Preferences(
        audio_languages=("es",), subtitle_languages=("es",), playlist_subfolder=False
    )
    for content in contents:
        report = local_engine(monkeypatch, media).download(
            URL, tmp_path / "all", False, replace(prefs, content=content)
        )
        assert report["downloaded"], report["failed"]
    archives = {path.name: path.read_text() for path in (tmp_path / "all").glob(".ytsd-*.txt")}
    assert archives == {
        ".ytsd-video.txt": "youtube abcdefghijk\n",
        ".ytsd-audio.txt": "youtube abcdefghijk es\n",
        ".ytsd-subtitles.txt": "youtube abcdefghijk es\n",
    }


@pytest.mark.parametrize("times", [1, ALWAYS])
def test_real_only_subtitles_with_a_limit(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    limited_files: dict[str, int],
    tmp_path: Path,
    times: int,
) -> None:
    add_subtitles(media)
    limited_files["es.srt"] = times
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    report = engine.download(URL, tmp_path / "limit", False, ONLY_SUBTITLES)
    assert report["downloaded"], report["failed"]
    assert wait.call_count == 1
    assert requests_of(media, "es.srt") == 2 and requests_of(media, "en.srt") == 1
    assert {name for name, _start in media[2]} == {"es.srt", "en.srt"}
    assert len(report["incomplete"]) == (0 if times == 1 else 1)
    assert len(list(Path(report["directory"]).glob("*.srt"))) == (2 if times == 1 else 1)


def test_real_only_subtitles_of_a_range(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitle_in_fragments(media, tmp_path)
    prefs = Preferences(content=SUBTITLES, subtitle_languages=("es",), automatic_subtitles=True)
    report = local_engine(monkeypatch, media).download(
        DownloadRequest(URL, TimeRange(1, 3)), tmp_path / "range", False, prefs
    )
    assert report["downloaded"], report["failed"]
    text = Path(report["items"][0]["subtitle_files"][0]["output"]).read_text(encoding="utf-8")
    assert text == "1\n00:00:00,500 --> 00:00:00,900\nPART 1\n"
    assert {name for name, _start in media[2]} == {"subtitle.m3u8", "part0.vtt", "part1.vtt"}


def test_real_only_subtitles_keeps_the_ones_that_can_be_converted(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_subtitles(media)
    subtitle = media[0]["subtitles"]["es"][0]
    # The server sends audio where the metadata promises WebVTT.
    subtitle.update(url=subtitle["url"].replace("es.srt", "es.m4a"), ext="vtt")
    report = local_engine(monkeypatch, media).download(
        URL, tmp_path / "damaged", False, ONLY_SUBTITLES
    )
    assert report["downloaded"], report["failed"]
    assert "could not be converted" in report["incomplete"][0]
    (saved,) = Path(report["directory"]).glob("*.srt")
    assert saved.name.endswith(".en.srt")


@pytest.mark.parametrize("time_range", [None, TimeRange(0, 2)])
def test_real_only_subtitles_keeps_the_text_after_a_blank_line(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, time_range: TimeRange | None
) -> None:
    add_subtitles(media)
    media[0]["subtitles"]["es"][0].update(
        url=media[0]["subtitles"]["es"][0]["url"].replace("es.srt", "part0.vtt"), ext="vtt"
    )
    (tmp_path / "part0.vtt").write_text(
        "WEBVTT\n\n00:00:00.160 --> 00:00:01.869\n \nhello world\n", encoding="utf-8"
    )
    prefs = Preferences(content=SUBTITLES, subtitle_languages=("es",))
    report = local_engine(monkeypatch, media).download(
        DownloadRequest(URL, time_range), tmp_path / "blank", False, prefs
    )
    assert report["downloaded"], report["failed"]
    text = Path(report["items"][0]["subtitle_files"][0]["output"]).read_text(encoding="utf-8")
    assert text == "1\n00:00:00,160 --> 00:00:01,869\nhello world\n"


ONLY_AUDIO = Preferences(content=AUDIO, audio_languages=("es", "en"))


def add_opus(media: Media, folder: Path, *, only: bool = False) -> None:
    """Offer each language also, or only, in Opus with a higher bitrate and its own labels."""
    formats = media[0]["formats"]
    for audio in formats[1:]:
        name = audio["format_id"]
        command = ["ffmpeg", "-v", "error", "-i", f"{name}.m4a", "-c:a", "libopus"]
        command += ["-metadata", "title=Source", "-metadata:s:a:0", "title=Source track"]
        subprocess.run(
            [*command, f"{name}.webm"], cwd=folder, check=True, capture_output=True, timeout=30
        )
        opus = {"format_id": f"{name}-opus", "acodec": "opus", "ext": "webm", "abr": 160}
        formats.append({**audio, **opus, "url": audio["url"].replace(".m4a", ".webm")})
    if only:
        del formats[1:3]


def audio_outputs(report: Any) -> list[Path]:
    return [Path(x["output"]) for x in report["items"][0]["audio_files"]]


def assert_audio(
    path: Path, language: str, codec: str, duration: float, *, tone: str | None = None
) -> None:
    data = probe(path)
    (stream,) = data["streams"]
    assert stream["codec_type"] == "audio" and stream["codec_name"] == codec
    assert stream["tags"]["language"] == {"es": "spa", "en": "eng"}[language]
    assert "title" not in {**stream["tags"], **data["format"].get("tags", {})}
    assert abs(float(data["format"]["duration"]) - duration) < 0.3
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000"]
    pcm = subprocess.run(
        [*command, "-f", "s16le", "-"], check=True, capture_output=True, timeout=15
    ).stdout
    samples = array("h", pcm)[2000:6000]
    frequency = sum(a <= 0 < b for a, b in pairwise(samples)) / (len(samples) / 8000)
    assert abs(frequency - {"es": 440, "en": 880}[tone or language]) < 10


@pytest.mark.parametrize("time_range", [None, TimeRange(1, 3)])
@pytest.mark.parametrize("only_opus", [False, True])
def test_real_only_audio_saves_one_file_for_each_language(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    tmp_path: Path,
    only_opus: bool,
    time_range: TimeRange | None,
) -> None:
    add_opus(media, tmp_path, only=only_opus)
    report = local_engine(monkeypatch, media).download(
        DownloadRequest(URL, time_range), tmp_path / "audio", False, ONLY_AUDIO
    )
    assert report["downloaded"] and not report["incomplete"], report
    suffix, source, codec = ("opus", "webm", "opus") if only_opus else ("m4a", "m4a", "aac")
    assert {name for name, _start in media[2]} == {f"es.{source}", f"en.{source}"}
    name = "Local sample [1-3s]" if time_range else "Local sample"
    for language, path in zip(("es", "en"), audio_outputs(report), strict=True):
        assert path.name == f"{name} [abcdefghijk].{language}.{suffix}"
        assert_audio(path, language, codec, 2 if time_range else 3)
    assert not list((Path(report["directory"]) / ".ytsd-work").iterdir())


def test_real_two_tracks_with_the_same_language_are_two_files(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    # The tone of each file tells which track it has.
    spanish, original = media[0]["formats"][1:]
    spanish["abr"] = 160
    original.update(language="es", abr=128, language_preference=10)
    prefs = replace(ONLY_AUDIO, audio_languages=("original", "es"))
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "audio", False, prefs)
    assert report["downloaded"] and not report["incomplete"], report
    names = ("es.original.m4a", "es.m4a")
    tones = ("en", "es")
    for path, name, tone in zip(audio_outputs(report), names, tones, strict=True):
        assert path.name == f"Local sample [abcdefghijk].{name}"
        assert_audio(path, "es", "aac", 3, tone=tone)
    media[2].clear()
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "audio", False, prefs)
    assert report["archived"] and not media[2]


@pytest.mark.parametrize("video_first", [False, True])
def test_real_audio_and_video_do_not_prevent_each_other(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, video_first: bool
) -> None:
    video = Preferences(audio_languages=("es",))
    order = (video, ONLY_AUDIO) if video_first else (ONLY_AUDIO, video)
    for prefs in order:
        media[2].clear()
        report = local_engine(monkeypatch, media).download(URL, tmp_path / "both", False, prefs)
        assert report["downloaded"], report
        assert bool(requests_of(media, "video.mp4")) == (prefs is video)
    folder = Path(report["directory"])
    assert len([*folder.glob("*.m4a")]) == 2 and len([*folder.glob("*.mkv")]) == 1
    media[2].clear()
    for prefs in order:
        report = local_engine(monkeypatch, media).download(URL, tmp_path / "both", False, prefs)
        assert report["archived"] and not media[2]


def test_real_both_audio_qualities_of_one_source_in_one_folder(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path
) -> None:
    add_opus(media, tmp_path)
    # Only the best Spanish track is an Opus one.
    media[0]["formats"][-1]["abr"] = 96
    folder = tmp_path / "both"
    compatible = replace(ONLY_AUDIO, playlist_subfolder=False, video_pause_seconds=0)
    best = replace(compatible, audio_quality=BEST_AUDIO)
    source = [DownloadRequest(URL), DownloadRequest(URL, CLIP)]
    assert not local_engine(monkeypatch, media).download(source, folder, False, compatible)[
        "failed"
    ]
    first = {path: path.read_bytes() for path in folder.glob("*.m4a")}
    assert len(first) == 4 and not list(folder.glob("*.opus"))
    media[2].clear()
    report = local_engine(monkeypatch, media).download(source, folder, False, best)
    assert len(report["downloaded"]) == 2, report["failed"]
    assert {name for name, _start in media[2]} == {"es.webm"}
    assert {path: path.read_bytes() for path in folder.glob("*.m4a")} == first
    assert len(list(folder.glob("*.opus"))) == 2
    assert_audio(folder / "001 - Local sample [abcdefghijk].es.opus", "es", "opus", 3)
    media[2].clear()
    for prefs in (compatible, best):
        engine = local_engine(monkeypatch, media)
        inspect = Mock()
        monkeypatch.setattr(engine, "_metadata", inspect)
        report = engine.download(source, folder, False, prefs)
        assert len(report["archived"]) == 2 and not inspect.called and not media[2]


@pytest.mark.parametrize("quality,codec", [(BEST_AUDIO, "opus"), (COMPATIBLE_AUDIO, "aac")])
def test_real_audio_quality_of_a_video(
    monkeypatch: pytest.MonkeyPatch, media: Media, tmp_path: Path, quality: str, codec: str
) -> None:
    add_opus(media, tmp_path)
    # English only has Opus, so it does not depend on the quality.
    del media[0]["formats"][2]
    prefs = Preferences(audio_languages=("es", "en"), video_audio_quality=quality)
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "video", False, prefs)
    assert report["downloaded"] and not report["items"][0]["missing_audio"], report
    streams = probe(Path(report["items"][0]["output"]))["streams"]
    audio = [x["codec_name"] for x in streams if x["codec_type"] == "audio"]
    assert audio == [codec, "opus"]
    # Another quality does not download an archived video again.
    media[2].clear()
    changed = COMPATIBLE_AUDIO if quality == BEST_AUDIO else BEST_AUDIO
    other = replace(prefs, video_audio_quality=changed)
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "video", False, other)
    assert report["archived"] and not media[2]


def test_real_only_audio_keeps_the_others_and_continues_the_partial_one(
    monkeypatch: pytest.MonkeyPatch, media: Media, stalled_files: set[str], tmp_path: Path
) -> None:
    # Partial work of the video.
    cancel_download(monkeypatch, media, stalled_files, tmp_path / "output")
    stalled_files.add("en.m4a")
    engine = local_engine(monkeypatch, media, small_reads=True)
    work = tmp_path / "output/Local sample/.ytsd-work"

    def cancel_after_data(step: int, _total: int, percentage: str) -> None:
        if step == 2 and float(percentage.rstrip("%")) >= 30:
            engine.cancel()

    engine.progress = cancel_after_data
    with pytest.raises(Cancelled):
        engine.download(URL, tmp_path / "output", False, ONLY_AUDIO)
    stalled_files.clear()
    (partial,) = work.glob("*/abcdefghijk.m4a.part")
    received = partial.stat().st_size
    assert received
    media[2].clear()
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "output", False, ONLY_AUDIO)
    assert report["downloaded"], report
    assert media[2] == [("en.m4a", received)]
    assert_audio(Path(report["directory"]) / "Local sample [abcdefghijk].en.m4a", "en", "aac", 3)
    assert list(work.glob("*/*.mp4.part")), "The partial video must be kept"


@pytest.mark.usefixtures("no_retry_wait")
@pytest.mark.parametrize("kind", ["hls", "dash"])
@pytest.mark.parametrize("time_range", [None, CLIP])
def test_real_only_audio_with_a_lost_part_saves_the_other_language(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    missing_files: dict[str, int],
    tmp_path: Path,
    kind: str,
    time_range: TimeRange | None,
) -> None:
    lost = use_parts(media, tmp_path, kind, "es")
    missing_files[lost] = ALWAYS
    source = DownloadRequest(URL, time_range)
    engine = local_engine(monkeypatch, media)
    report = engine.download(source, tmp_path / "output", False, ONLY_AUDIO)
    assert report["downloaded"] and "a part of the audio" in report["incomplete"][0], report
    assert "://" not in report["incomplete"][0] and str(tmp_path) not in report["incomplete"][0]
    assert not list(Path(report["directory"]).glob("*.es.*"))

    missing_files.clear()
    media[2].clear()
    report = local_engine(monkeypatch, media).download(
        source, tmp_path / "output", False, ONLY_AUDIO
    )
    assert report["downloaded"], report
    assert not requests_of(media, "en.m4a") and not requests_of(media, "video.mp4")
    output = Path(report["items"][0]["audio_files"][0]["output"])
    assert_audio(output, "es", "aac", time_range.duration(3) if time_range else 3)


def test_real_only_audio_with_a_temporary_limit(
    monkeypatch: pytest.MonkeyPatch, media: Media, limited_files: dict[str, int], tmp_path: Path
) -> None:
    limited_files["es.m4a"] = 1
    engine = local_engine(monkeypatch, media)
    wait = Mock()
    monkeypatch.setattr(engine, "_wait", wait)
    report = engine.download(URL, tmp_path / "limit", False, ONLY_AUDIO)
    assert report["downloaded"] and not report["incomplete"], report
    assert wait.call_count == 1 and requests_of(media, "es.m4a") == 2


@pytest.mark.parametrize("content", [VIDEO, AUDIO])
@pytest.mark.parametrize("time_range", [None, CLIP])
def test_real_rejected_result_is_acquired_again(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    short_files: set[str],
    tmp_path: Path,
    content: str,
    time_range: TimeRange | None,
) -> None:
    # The media lasts 3 seconds, less than the usual tolerance and a short answer.
    monkeypatch.setattr("youtube_smart_downloader.engine._DURATION_TOLERANCE_SECONDS", 1)
    names = ("es.m4a",) if content == AUDIO else ("video.mp4", "es.m4a")
    for name in names:
        command = ["ffmpeg", "-v", "error", "-i", name, "-t", "0.5", "-c", "copy", f"short-{name}"]
        subprocess.run(command, cwd=tmp_path, check=True, capture_output=True, timeout=30)
    short_files.update(names)
    source = DownloadRequest(URL, time_range)
    prefs = Preferences(content=content, audio_languages=("es",))
    folder = tmp_path / "output"
    report = local_engine(monkeypatch, media).download(source, folder, False, prefs)
    assert "appears incomplete" in report["failed"][0], report

    short_files.clear()
    media[2].clear()
    report = local_engine(monkeypatch, media).download(source, folder, False, prefs)
    assert report["downloaded"], report["failed"]
    for name in names:
        assert requests_of(media, name), "The rejected media must not be reused"
    output = audio_outputs(report)[0] if content == AUDIO else report["items"][0]["output"]
    duration = float(probe(Path(output))["format"]["duration"])
    assert abs(duration - (time_range.duration(3) or 0 if time_range else 3)) < 0.3


UNREAD_TIMEOUT_SECONDS = 20
GAP = "failed too many times, skipping"


def read_late(
    monkeypatch: pytest.MonkeyPatch,
    engine: DownloadEngine,
    folder: Path,
    text: str,
    then: Callable[[], None] = lambda: None,
) -> None:
    """Read the first line with a text only after yt-dlp has joined all the tracks."""
    run = engine.runner.run
    waited: list[bool] = []

    def late_run(command: list[str], **kwargs: Any) -> str:
        on_line = kwargs.get("on_line")

        def late_line(line: str) -> None:
            if text in line and not waited:
                limit = time.monotonic() + UNREAD_TIMEOUT_SECONDS
                while not (joined := [*folder.rglob("abcdefghijk.mkv")]):
                    assert time.monotonic() < limit, "yt-dlp did not finish the media"
                    time.sleep(0.05)
                waited.append(bool(joined))
                then()
            if on_line:
                on_line(line)

        return run(command, **{**kwargs, "on_line": late_line})

    monkeypatch.setattr(engine.runner, "run", late_run)


def use_ffmpeg(media: Media, folder: Path, track: str, *, delegated: bool = False) -> str:
    """Offer a track as HLS that FFmpeg downloads. Return the second part."""
    lost = use_parts(media, folder, "hls", track)
    (media_format,) = (f for f in media[0]["formats"] if f["format_id"] == track)
    if delegated:
        # The native downloader does not support this encryption. After the last part, it does
        # not change how FFmpeg reads the others.
        with (folder / f"{track}-hls.m3u8").open("a", encoding="utf-8") as playlist:
            playlist.write('#EXT-X-KEY:METHOD=SAMPLE-AES,URI="data:text/plain,key"\n')
    else:
        media_format["protocol"] = "m3u8"
    return lost


def track_packets(path: str, audios: int) -> list[int]:
    return [count_packets(path, "v"), *(count_packets(path, f"a:{x}") for x in range(audios))]


@pytest.mark.parametrize(
    ("ending", "tracks", "delegated"),
    [
        ("failure", ("v",), False),
        ("failure", ("v",), True),
        ("failure", ("es",), False),
        ("failure", ("v", "es"), False),
        ("limit", ("v",), False),
        ("limit", ("es",), False),
        ("cancel", ("v",), False),
        # Only the beginning of the direct video is read.
        ("cancel at the video", ("es",), False),
    ],
)
def test_real_track_that_ffmpeg_finished_with_a_gap_is_not_reused(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    missing_files: dict[str, int],
    limited_files: dict[str, int],
    tmp_path: Path,
    ending: str,
    tracks: tuple[str, ...],
    delegated: bool,
) -> None:
    lost = [use_ffmpeg(media, tmp_path, track, delegated=delegated) for track in tracks]
    # With both, the direct English audio is between the two tracks of FFmpeg.
    languages = ("en", "es") if len(tracks) > 1 else ("es",)
    prefs = Preferences(audio_languages=languages)
    whole = local_engine(monkeypatch, media).download(URL, tmp_path / "whole", False, prefs)
    assert whole["downloaded"], whole["failed"]
    media[2].clear()
    folder = tmp_path / "output"
    engine = local_engine(monkeypatch, media)
    if ending == "limit":
        limited_files.update(dict.fromkeys(lost, 1))
        monkeypatch.setattr(engine, "_wait", Mock())
        read_late(monkeypatch, engine, folder, "HTTP error 429")
        report = engine.download(URL, folder, False, prefs)
    else:
        missing_files.update(dict.fromkeys(lost, ALWAYS))
        if ending == "failure":
            read_late(monkeypatch, engine, folder, GAP)
            engine.download(URL, folder, False, prefs)
            assert_part_lost(engine, tmp_path)
        else:
            text = GAP if ending == "cancel" else "[download] Destination: "
            read_late(monkeypatch, engine, folder, text, engine.cancel)
            with pytest.raises(Cancelled):
                engine.download(URL, folder, False, prefs)
        missing_files.clear()
        report = local_engine(monkeypatch, media).download(URL, folder, False, prefs)
    assert report["downloaded"], report["failed"]
    count = len(languages)
    assert track_packets(report["items"][0]["output"], count) == track_packets(
        whole["items"][0]["output"], count
    )
    if tracks == ("es",) and ending != "cancel at the video":
        assert requests_of(media, "video.mp4") == 1, "The confirmed video must be kept"


@pytest.mark.parametrize("failure", ["missing", "limited"])
def test_real_failure_of_the_first_request_of_a_track_keeps_the_finished_one(
    monkeypatch: pytest.MonkeyPatch,
    media: Media,
    missing_files: dict[str, int],
    limited_files: dict[str, int],
    tmp_path: Path,
    failure: str,
) -> None:
    # yt-dlp never writes the destination of the audio.
    (missing_files if failure == "missing" else limited_files)["es.m4a"] = ALWAYS
    prefs = Preferences(audio_languages=("es",))
    engine = local_engine(monkeypatch, media)
    monkeypatch.setattr(engine, "_wait", Mock())
    report = engine.download(URL, tmp_path / "output", False, prefs)
    assert report["failed"] and not report["downloaded"], report
    missing_files.clear()
    limited_files.clear()
    report = local_engine(monkeypatch, media).download(URL, tmp_path / "output", False, prefs)
    assert report["downloaded"], report["failed"]
    assert requests_of(media, "video.mp4") == 1, "The finished video must be kept"
