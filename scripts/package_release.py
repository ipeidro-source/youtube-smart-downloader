"""Package the final tested executable and its notices; describe and hash the published files."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
from importlib.metadata import version as package_version
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from youtube_smart_downloader.release_metadata import load_release_metadata


def build_provenance(root: Path, version: str) -> dict[str, str | None]:
    """Identify the source, CI run and tools of a build. The run is null in a local build."""
    commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True)
    return {
        "version": version,
        "commit": commit.strip(),
        "repository": os.environ.get("GITHUB_REPOSITORY"),
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        "python": platform.python_version(),
        "pyinstaller": package_version("pyinstaller"),
        "uv": (root / "tools/uv/version").read_text(encoding="utf-8").strip(),
    }


def package_release(
    directory: Path, version: str, provenance: dict[str, str | None]
) -> tuple[Path, Path]:
    """Create the portable ZIP, PROVENANCE.json and SHA256SUMS.txt in the directory."""
    names = (
        "YouTubeSmartDownloader.exe",
        "LICENSE.txt",
        "THIRD_PARTY_NOTICES.txt",
        "THIRD_PARTY_COMPONENTS.json",
        "THIRD_PARTY.md",
        "PRIVACY.md",
        "UNINSTALL.md",
    )
    for name in names:
        if not (directory / name).is_file():
            raise ValueError(f"Missing release file: {name}")
    bundle = directory / f"YouTubeSmartDownloader-{version}-Windows-x64.zip"
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(directory / name, arcname=name)
    # LF endings on Windows too: sha256sum rejects CRLF.
    origin = directory / "PROVENANCE.json"
    origin.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8", newline="\n")
    checksums = directory / "SHA256SUMS.txt"
    lines = []
    for path in (directory / names[0], bundle, origin):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {path.name}\n")
    checksums.write_text("".join(lines), encoding="utf-8", newline="\n")
    return bundle, checksums


def main() -> None:
    """Package the executable of the distribution directory."""
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=root / "dist")
    directory = parser.parse_args().directory.resolve()
    metadata = load_release_metadata(root)
    bundle, checksums = package_release(
        directory, metadata.version, build_provenance(root, metadata.version)
    )
    print(f"Created {bundle.name} and {checksums.name}")


if __name__ == "__main__":
    main()
