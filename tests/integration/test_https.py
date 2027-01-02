"""Temporal ranges over HTTPS, which FFmpeg reads by itself, from a local server.

Only the CI of macOS has the FFmpeg that the application downloads. The older ones of the other
systems do not verify the servers. real_downloads.py repeats these tests on the three systems.
"""

import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.core import Preferences
from youtube_smart_downloader.engine import DownloadEngine
from youtube_smart_downloader.requests import DownloadRequest, TimeRange
from youtube_smart_downloader.storage import DownloadReport
from youtube_smart_downloader.tools import ToolPaths

URL = "https://www.youtube.com/watch?v=abcdefghijk"
STORED_MEDIA = Path(__file__).resolve().parents[1] / "media"
NAMES = ("video.mp4", "es.m4a")


@pytest.fixture
def tools() -> ToolPaths:
    if sys.platform != "darwin":
        pytest.skip("Only macOS has here the FFmpeg that the application downloads")
    return ToolPaths.in_path()


class Handler(BaseHTTPRequestHandler):
    """Serve the stored media, also in parts."""

    server: "Server"

    def do_GET(self) -> None:
        name = self.path.lstrip("/")
        self.server.requested.append(name)
        if name not in NAMES:
            self.send_error(404)
            return
        content = (STORED_MEDIA / name).read_bytes()
        match = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(match[1]) if match else 0
        end = int(match[2]) + 1 if match and match[2] else len(content)
        part = content[start:end]
        self.send_response(206 if match else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(part)))
        if match:
            last = start + len(part) - 1
            self.send_header("Content-Range", f"bytes {start}-{last}/{len(content)}")
        self.end_headers()
        try:
            self.wfile.write(part)
        except OSError:
            pass  # FFmpeg closes the connection when it has what it needs.

    def log_message(self, *args: Any) -> None:
        pass


class Server(ThreadingHTTPServer):
    """An HTTPS server that remembers what it was asked for, once the client accepted it."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.address = f"https://localhost:{self.server_port}"
        self.requested: list[str] = []

    def handle_error(self, *args: Any) -> None:
        """A client that rejects the certificate is part of the test."""


@pytest.fixture
def certificate(tmp_path: Path) -> Path:
    """Create a certificate for localhost, signed by itself, in the same file as its key."""
    openssl = shutil.which("openssl")
    assert openssl is not None, "These tests need openssl"
    path, key = tmp_path / "localhost.pem", tmp_path / "localhost.key"
    config = tmp_path / "openssl.cnf"
    config.write_text(
        "[req]\nprompt=no\ndistinguished_name=name\nx509_extensions=extensions\n"
        "[name]\nCN=localhost\n"
        "[extensions]\nsubjectAltName=DNS:localhost\nbasicConstraints=critical,CA:TRUE\n",
        encoding="ascii",
    )
    command = [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
    command += ["-config", str(config), "-keyout", str(key), "-out", str(path)]
    subprocess.run(command, check=True, capture_output=True, timeout=30)
    return path


@pytest.fixture
def server(certificate: Path) -> Iterator[Server]:
    """Serve over HTTPS with that certificate."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, certificate.with_suffix(".key"))
    with Server() as https:
        # The handshake is made when the first data is read, in the thread of each connection.
        https.socket = context.wrap_socket(
            https.socket, server_side=True, do_handshake_on_connect=False
        )
        thread = threading.Thread(target=https.serve_forever, args=(0.01,))
        thread.start()
        yield https
        https.shutdown()
        thread.join()


@pytest.fixture
def trusted(certificate: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Trust in the certificate. On Windows, FFmpeg only uses the ones of the computer."""
    monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
    if sys.platform != "win32":
        yield
        return
    if not os.environ.get("CI"):
        pytest.skip("It would change the certificates of this computer")
    subprocess.run(["certutil", "-addstore", "Root", str(certificate)], check=True, timeout=30)
    yield
    # The name of the certificate. The computer of CI is also deleted.
    subprocess.run(["certutil", "-delstore", "Root", "localhost"], check=False, timeout=30)


def download_range(
    tools: ToolPaths, server: Server, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> DownloadReport:
    """Download from second 1 to 2 with yt-dlp, which starts FFmpeg."""
    video, audio = (f"{server.address}/{name}" for name in NAMES)
    common = {"protocol": "https"}
    info = {
        "id": "abcdefghijk",
        "title": "Local sample",
        "duration": 3,
        "extractor": "youtube",
        "extractor_key": "Youtube",
        "webpage_url": server.address + "/watch",
        "formats": [
            {"format_id": "v", "url": video, "ext": "mp4", "vcodec": "avc1", "acodec": "none"}
            | {"height": 180}
            | common,
            {"format_id": "es", "url": audio, "ext": "m4a", "vcodec": "none", "acodec": "mp4a"}
            | {"language": "es", "abr": 128}
            | common,
        ],
    }
    # yt-dlp has to use the programs that it receives, and not look for others.
    monkeypatch.setenv("PATH", "")
    engine = DownloadEngine(Mock(), Mock(), tools=tools)
    monkeypatch.setattr(engine, "missing_tools", lambda: [])
    monkeypatch.setattr(engine, "_metadata", lambda *args, **kwargs: info)
    preferences = Preferences(container="mp4", language="es")
    request = DownloadRequest(URL, TimeRange(1, 2))
    return engine.download(request, folder / "output", False, preferences)


def test_range_is_downloaded_from_a_trusted_server(
    tools: ToolPaths,
    server: Server,
    trusted: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = download_range(tools, server, tmp_path, monkeypatch)
    assert report["downloaded"] and not report["failed"], report
    command = [tools.ffprobe, "-v", "error", "-show_format", "-of", "json"]
    command.append(report["items"][0]["output"])
    probe = subprocess.run(command, capture_output=True, check=True, timeout=60)
    assert abs(float(json.loads(probe.stdout)["format"]["duration"]) - 1) < 0.6


def test_range_is_rejected_if_the_certificate_is_not_valid(
    tools: ToolPaths, server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = download_range(tools, server, tmp_path, monkeypatch)
    assert report["failed"] and not report["downloaded"], report
    assert server.requested == []
