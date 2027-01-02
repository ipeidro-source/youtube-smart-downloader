"""Publish a new version on a local server, to test the update without GitHub.

The file is the one that this system downloads: the executable on Windows, the package on Linux.

Only executables built with "build_application.py --update-origin" and the address of this server
use it.
"""

import argparse
import hashlib
import json
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Self

from youtube_smart_downloader.tool_releases import APPLICATION_DISTRIBUTION, Release

_CHUNK_BYTES = 256 * 1024


class ReleaseServer(ThreadingHTTPServer):
    """Answer like GitHub for one immutable release, whose download is a local file."""

    daemon_threads = True

    def __init__(
        self, file: Path, version: str, *, port: int = 0, download_seconds: float = 0
    ) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.download_seconds = download_seconds
        self.origin = f"http://127.0.0.1:{self.server_port}"
        release = Release("stable", version, APPLICATION_DISTRIBUTION)
        content = file.read_bytes()
        checksums = f"{hashlib.sha256(content).hexdigest()}  {release.file}\n".encode()
        entry = {
            "tag_name": release.tag,
            "draft": False,
            "prerelease": False,
            "immutable": True,
            "published_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "assets": [
                {"name": release.file, "size": len(content)},
                {"name": release.checksums, "size": len(checksums)},
            ],
        }
        folder = f"/{release.repository}/releases/download/{release.tag}"
        self.download = f"{folder}/{release.file}"
        self.answers = {
            f"/repos/{release.repository}/releases": json.dumps([entry]).encode(),
            self.download: content,
            f"{folder}/{release.checksums}": checksums,
        }

    def __enter__(self) -> Self:
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.shutdown()
        self.server_close()


class _Handler(BaseHTTPRequestHandler):
    server: ReleaseServer

    def do_GET(self) -> None:
        path = self.path.partition("?")[0]
        content = self.server.answers.get(path)
        if content is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        chunks = range(0, len(content), _CHUNK_BYTES)
        pause = self.server.download_seconds / len(chunks) if path == self.server.download else 0
        try:
            for start in chunks:
                self.wfile.write(content[start : start + _CHUNK_BYTES])
                time.sleep(pause)
        except ConnectionError:
            pass  # The user cancelled the download.


def main() -> None:
    """Serve one version until it is interrupted."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="executable on Windows, .tar.gz on Linux")
    parser.add_argument("version", help="version that is announced, such as 9.9.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--download-seconds", type=float, default=0, help="makes the download last this long"
    )
    args = parser.parse_args()
    server = ReleaseServer(
        args.file, args.version, port=args.port, download_seconds=args.download_seconds
    )
    print(f"Version {args.version} on {server.origin}. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
