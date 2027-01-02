"""Build the application for the system in use, as a local computer and CI do."""

import argparse
import shutil
from pathlib import Path

from youtube_smart_downloader import platforms
from youtube_smart_downloader.app_update import ORIGIN_FILE
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.release_metadata import load_release_metadata

ROOT = Path(__file__).resolve().parents[1]

NAME = "YouTubeSmartDownloader"
RESULTS: dict[System, str] = {
    "windows": f"{NAME}.exe",
    "linux": NAME,
    "macos": f"{NAME}.app",
}
"""What is built in each system. Installed versions for Windows look for its name."""

DOCUMENTS = (
    "LICENSE.txt",
    "THIRD_PARTY_NOTICES.txt",
    "THIRD_PARTY_COMPONENTS.json",
    "THIRD_PARTY.md",
    "PRIVACY.md",
    "UNINSTALL.md",
)
"""Documents inside the application and next to it. application.spec writes the two generated."""

RESOURCES = ROOT / "build/release-resources"
NOTICES = RESOURCES / "release-docs"
VERSION_FILE = RESOURCES / "windows-version.txt"


def prepare_resources(update_origin: str | None) -> None:
    """Write what application.spec includes, without anything of an earlier build."""
    shutil.rmtree(RESOURCES, ignore_errors=True)
    NOTICES.mkdir(parents=True)
    VERSION_FILE.write_text(load_release_metadata(ROOT).version_resource(), encoding="utf-8")
    shutil.copyfile(ROOT / "LICENSE", NOTICES / "LICENSE.txt")
    for name in ("PRIVACY", "UNINSTALL", "THIRD_PARTY"):
        shutil.copyfile(ROOT / f"docs/{name}.md", NOTICES / f"{name}.md")
    if update_origin:
        (RESOURCES / ORIGIN_FILE).write_text(update_origin.rstrip("/"), encoding="utf-8")


def main() -> None:
    """Build the application and its documents in the distribution directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--update-origin",
        metavar="URL",
        help="only to test the update: look for new versions in this local server "
        "(see scripts/serve_update.py). Never publish that application",
    )
    args = parser.parse_args()
    import PyInstaller.__main__

    if args.update_origin and not args.update_origin.startswith("http://127.0.0.1:"):
        parser.error("--update-origin only accepts a local server, such as http://127.0.0.1:8765")
    folder = args.dist_dir.resolve()
    prepare_resources(args.update_origin)
    PyInstaller.__main__.run(
        [
            *("--noconfirm", "--clean", "--distpath", str(folder)),
            *("--workpath", str(ROOT / "build"), str(ROOT / "scripts/application.spec")),
        ]
    )
    for name in DOCUMENTS:
        shutil.copyfile(NOTICES / name, folder / name)
    print(f"Created {RESULTS[platforms.system()]}")


if __name__ == "__main__":
    main()
