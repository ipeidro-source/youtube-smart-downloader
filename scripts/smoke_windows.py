"""Check actual Tk/CTk startup in the packaged executable, without user dialogs."""

import argparse
import tempfile
import threading
from pathlib import Path

from youtube_smart_downloader import __version__
from youtube_smart_downloader.app_update import SMOKE_TEST_OPTION, reports_version
from youtube_smart_downloader.processes import Cancelled, ProcessRunner


def main() -> None:
    """Start the executable and exit with an error if its window does not open."""
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, default=root / "dist/YouTubeSmartDownloader.exe")
    executable = parser.parse_args().executable.resolve()
    with tempfile.TemporaryDirectory(prefix="ytsd-smoke-") as folder:
        result = Path(folder) / "startup.json"
        event = threading.Event()
        timeout = threading.Timer(45, event.set)
        timeout.start()
        try:
            ProcessRunner(event).run([str(executable), SMOKE_TEST_OPTION, str(result)])
        except Cancelled as exc:
            raise SystemExit(
                "The executable did not finish its startup check within 45 seconds"
            ) from exc
        finally:
            timeout.cancel()
        if not reports_version(result, __version__):
            raise SystemExit("The executable did not confirm UI startup and its version")
    print("OK: the executable initialized CustomTkinter and processed events.")


if __name__ == "__main__":
    main()
