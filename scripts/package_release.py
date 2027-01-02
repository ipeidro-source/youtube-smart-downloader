"""Package the built application and its notices; describe and hash the published files."""

import argparse
import os
import platform
import stat
import subprocess
import tarfile
from collections.abc import Iterator
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_application import DOCUMENTS, NAME, RESULTS, ROOT
from combine_release import write_description

from youtube_smart_downloader import platforms
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.release_metadata import load_release_metadata

PACKAGES: dict[System, str] = {
    "windows": f"{NAME}-{{version}}-Windows-x64.zip",
    "linux": f"{NAME}-{{version}}-Linux-x64.tar.gz",
    "macos": f"{NAME}-{{version}}-macOS-arm64-preview.zip",
}
"""Package of each system. Installed versions depend on these names and on the ones inside."""


def package_folder(system: System) -> str:
    """Return the folder inside the package, which the one of Windows does not have."""
    return "" if system == "windows" else NAME


def build_provenance(version: str) -> dict[str, Any]:
    """Identify the source, CI run and tools of a build. The run is null in a local build."""
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True)
    tools = {
        "python": platform.python_version(),
        "pyinstaller": package_version("pyinstaller"),
        "uv": (ROOT / "tools/uv/version").read_text(encoding="utf-8").strip(),
    }
    return {
        "version": version,
        "commit": commit.strip(),
        "repository": os.environ.get("GITHUB_REPOSITORY"),
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
        **tools,
        "systems": {platforms.system(): {"platform": platform.platform(), **tools}},
    }


def _contents(directory: Path, system: System) -> Iterator[tuple[Path, str]]:
    """List the files of the package and their names in it."""
    folder = package_folder(system)
    for name in (RESULTS[system], *DOCUMENTS):
        path = directory / name
        if not path.exists():
            raise ValueError(f"Missing release file: {name}")
        for item in (path, *sorted(path.rglob("*"))):
            yield item, (Path(folder) / item.relative_to(directory)).as_posix()


def _write_tar(bundle: Path, contents: list[tuple[Path, str]]) -> None:
    def without_builder(item: tarfile.TarInfo) -> tarfile.TarInfo:
        item.uid = item.gid = 0
        item.uname = item.gname = ""
        item.mode = 0o755 if item.mode & stat.S_IXUSR else 0o644
        return item

    with tarfile.open(bundle, "w:gz") as archive:
        for path, name in contents:
            archive.add(path, name, recursive=False, filter=without_builder)


def _write_zip(bundle: Path, contents: list[tuple[Path, str]]) -> None:
    with ZipFile(bundle, "w", compression=ZIP_DEFLATED) as archive:
        for path, name in contents:
            if path.is_symlink():
                # The signature of macOS needs the links, which ZipFile would follow.
                link = ZipInfo(name)
                link.create_system = 3  # Unix.
                link.external_attr = (stat.S_IFLNK | 0o755) << 16
                archive.writestr(link, os.readlink(path))
            else:
                archive.write(path, name)


def package_release(
    directory: Path, version: str, provenance: dict[str, Any], system: System
) -> Path:
    """Create the package, PROVENANCE.json and SHA256SUMS.txt in the directory."""
    contents = list(_contents(directory, system))
    bundle = directory / PACKAGES[system].format(version=version)
    write = _write_tar if bundle.suffix == ".gz" else _write_zip
    write(bundle, contents)
    # Windows also publishes the executable, which the installed versions download.
    executable = [RESULTS[system]] if system == "windows" else []
    write_description(directory, [*executable, bundle.name], provenance)
    return bundle


def main() -> None:
    """Package the application of the distribution directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "dist")
    directory = parser.parse_args().directory.resolve()
    if not platforms.can_download_tools():
        raise SystemExit("The packages are only for x64, and for arm64 on macOS")
    version = load_release_metadata(ROOT).version
    bundle = package_release(directory, version, build_provenance(version), platforms.system())
    print(f"Created {bundle.name}")


if __name__ == "__main__":
    main()
