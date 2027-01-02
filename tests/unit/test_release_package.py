"""Check the final packages of each system, their hashes and the files of the release."""

import hashlib
import json
import os
import re
import sys
import tarfile
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from build_application import DOCUMENTS, RESULTS
from combine_release import combine
from package_release import build_provenance, package_release

from youtube_smart_downloader import platforms
from youtube_smart_downloader.app_update import (
    AFTER_UPDATE_OPTION,
    SMOKE_TEST_OPTION,
    write_result,
)
from youtube_smart_downloader.managed_tools import extract
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.tool_releases import (
    APPLICATION_DISTRIBUTION,
    Release,
    published_sha256,
)

ROOT = Path(__file__).resolve().parents[2]
CONTENT = b"final executable content\0\xff"
NAMES: dict[System, list[str]] = {
    "windows": ["YouTubeSmartDownloader.exe", "YouTubeSmartDownloader-1.2.3-Windows-x64.zip"],
    "linux": ["YouTubeSmartDownloader-1.2.3-Linux-x64.tar.gz"],
    "macos": ["YouTubeSmartDownloader-1.2.3-macOS-arm64-preview.zip"],
}


def provenance(system: System) -> dict[str, Any]:
    origin = {"version": "1.2.3", "commit": "0" * 40, "repository": "owner/name", "run_id": "42"}
    return {**origin, "python": system, "systems": {system: {"python": system}}}


def build(folder: Path, system: System) -> Path:
    """Create what the build leaves, without running PyInstaller, and package it."""
    folder.mkdir()
    for name in DOCUMENTS:
        (folder / name).write_bytes(name.encode())
    application = folder / RESULTS[system]
    if system == "macos":
        (application / "Contents/MacOS").mkdir(parents=True)
        application = application / "Contents/MacOS/YouTubeSmartDownloader"
    application.write_bytes(CONTENT)
    application.chmod(0o755)
    return package_release(folder, "1.2.3", provenance(system), system)


def checksums(folder: Path) -> dict[str, str]:
    """Read the checksums, after comparing them with the files."""
    text = (folder / "SHA256SUMS.txt").read_bytes()
    # sha256sum on Linux rejects CRLF, and the release workflow uses it.
    assert b"\r" not in text
    found = {name: digest for digest, name in (x.split("  ") for x in text.decode().splitlines())}
    for name, digest in found.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    return found


def test_windows_package_keeps_the_contract_with_the_installed_versions(tmp_path: Path) -> None:
    folder = tmp_path / "dist"
    with ZipFile(build(folder, "windows")) as archive:
        assert set(archive.namelist()) == {"YouTubeSmartDownloader.exe", *DOCUMENTS}
        assert archive.read("YouTubeSmartDownloader.exe") == CONTENT
    assert list(checksums(folder)) == [*NAMES["windows"], "PROVENANCE.json"]


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_each_system_finds_and_verifies_its_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system: System
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    folder = tmp_path / "dist"
    build(folder, system)
    application = Release("stable", "1.2.3", APPLICATION_DISTRIBUTION)
    download = folder / application.file
    text = (folder / application.checksums).read_text(encoding="utf-8")
    expected = hashlib.sha256(download.read_bytes()).hexdigest()
    assert published_sha256(text, application.file) == [expected]
    # Only the package of Linux is opened by the installed version.
    assert (application.distribution.download.content is not None) is (system == "linux")
    if system == "linux":
        extract(download, APPLICATION_DISTRIBUTION, tmp_path, stored_as="new version")
        assert (tmp_path / "new version").read_bytes() == CONTENT


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no permission to run")
def test_linux_package_can_run_and_does_not_name_its_builder(tmp_path: Path) -> None:
    folder = tmp_path / "dist"
    with tarfile.open(build(folder, "linux")) as archive:
        members = {item.name: item for item in archive.getmembers()}
        prefix = "YouTubeSmartDownloader/"
        names = {prefix + name for name in ("YouTubeSmartDownloader", *DOCUMENTS)}
        assert set(members) == names
        for name, item in members.items():
            executable = name == prefix + "YouTubeSmartDownloader"
            assert item.mode == (0o755 if executable else 0o644)
            assert (item.uid, item.gid, item.uname, item.gname) == (0, 0, "", "")
    assert list(checksums(folder)) == [*NAMES["linux"], "PROVENANCE.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows needs permission to create links")
def test_macos_package_keeps_links_and_permissions(tmp_path: Path) -> None:
    folder = tmp_path / "dist"
    build(folder, "macos")
    application = folder / "YouTubeSmartDownloader.app/Contents"
    (application / "Resources").mkdir()
    (application / "Resources/library").write_bytes(b"library")
    (application / "Frameworks").symlink_to("Resources")
    (application / "MacOS/link").symlink_to("../Resources/library")
    package = package_release(folder, "1.2.3", provenance("macos"), "macos")
    assert package.name == NAMES["macos"][0]
    with ZipFile(package) as archive:
        modes = {item.filename: item.external_attr >> 16 for item in archive.infolist()}
        prefix = "YouTubeSmartDownloader/YouTubeSmartDownloader.app/Contents/"
        assert oct(modes[prefix + "MacOS/YouTubeSmartDownloader"]) == "0o100755"
        for name, target in (("Frameworks", "Resources"), ("MacOS/link", "../Resources/library")):
            assert oct(modes[prefix + name]) == "0o120755"
            assert archive.read(prefix + name).decode() == target
        assert not [name for name in modes if name.startswith(prefix + "Frameworks/")]
        assert {f"YouTubeSmartDownloader/{name}" for name in DOCUMENTS} < set(modes)


@pytest.mark.parametrize("system", ["windows", "linux", "macos"])
def test_packaging_refuses_a_build_without_its_notices(tmp_path: Path, system: System) -> None:
    (tmp_path / RESULTS[system]).write_bytes(b"binary")
    with pytest.raises(ValueError, match="Missing release file: LICENSE.txt"):
        package_release(tmp_path, "1.2.3", provenance(system), system)
    assert not [name for name in os.listdir(tmp_path) if name.endswith((".zip", ".gz"))]


def test_provenance_identifies_commit_run_and_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    found = build_provenance("1.2.3")
    assert re.fullmatch(r"[0-9a-f]{40}", found["commit"])
    assert found["run_id"] == "42"
    assert found["uv"] == (ROOT / "tools/uv/version").read_text().strip()
    assert found["python"] and found["pyinstaller"]
    tools = found["systems"][platforms.system()]
    assert all(tools[name] == found[name] for name in ("python", "pyinstaller", "uv"))


@pytest.fixture
def parts(tmp_path: Path) -> Path:
    """The artifacts of the three systems, in folders with any name."""
    folder = tmp_path / "parts"
    folder.mkdir()
    for number, system in enumerate(NAMES):
        built = tmp_path / system
        build(built, system)
        part = folder / f"artifact-{number}"
        part.mkdir()
        for name in (*NAMES[system], "PROVENANCE.json", "SHA256SUMS.txt"):
            (built / name).rename(part / name)
    return folder


def test_a_release_has_the_files_that_each_system_tested(parts: Path, tmp_path: Path) -> None:
    release = tmp_path / "release"
    before = {path.name: path.read_bytes() for path in parts.glob("*/YouTube*")}
    combine(parts, release)
    names = [name for system in NAMES.values() for name in system]
    assert list(checksums(release)) == [*names, "PROVENANCE.json"]
    assert {path.name for path in release.iterdir()} == {*checksums(release), "SHA256SUMS.txt"}
    assert {name: (release / name).read_bytes() for name in names} == before
    found = json.loads((release / "PROVENANCE.json").read_text(encoding="utf-8"))
    tools = {system: {"python": system} for system in NAMES}
    assert found == {**provenance("windows"), "systems": tools}


def found_by_version_0_5_0(entry: dict[str, Any], sums: str) -> tuple[str, str, str] | None:
    """Return the tag, file and checksum that version 0.5.0 for Windows would download.

    These are the rules of a published version, which can no longer change. Do not correct them.
    """
    if entry["draft"] or entry["prerelease"] or entry.get("immutable") is not True:
        return None
    version = entry["tag_name"].removeprefix("v")
    number = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
    if not entry["tag_name"].startswith("v") or not re.fullmatch(number, version):
        return None
    sizes = {asset["name"]: int(asset["size"]) for asset in entry["assets"]}
    file = "YouTubeSmartDownloader.exe"
    if file not in sizes or "SHA256SUMS.txt" not in sizes:
        return None
    lines = [line.split() for line in sums.splitlines()]
    found = [line[0] for line in lines if len(line) == 2 and line[1] == file]
    valid = [value.lower() for value in found if re.fullmatch(r"[0-9A-Fa-f]{64}", value)]
    return (f"v{version}", file, valid[0]) if len(valid) == 1 else None


def test_version_0_5_0_for_windows_accepts_the_release(parts: Path, tmp_path: Path) -> None:
    release = tmp_path / "release"
    combine(parts, release)
    entry = {
        "tag_name": "v1.2.3",
        "draft": False,
        "prerelease": False,
        "immutable": True,
        "assets": [{"name": p.name, "size": p.stat().st_size} for p in release.iterdir()],
    }
    sums = (release / "SHA256SUMS.txt").read_text(encoding="utf-8")
    tag, file, digest = found_by_version_0_5_0(entry, sums) or ("", "", "")
    assert (tag, file) == ("v1.2.3", "YouTubeSmartDownloader.exe")
    assert hashlib.sha256((release / file).read_bytes()).hexdigest() == digest
    # It starts the new version with these options, and reads the file that it writes.
    assert (SMOKE_TEST_OPTION, AFTER_UPDATE_OPTION) == ("--smoke-test", "--after-update")
    write_result(tmp_path / "result.json", "1.2.3")
    result = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    assert result["status"] == "ok" and result["version"] == "1.2.3"


def test_a_release_needs_every_system(parts: Path, tmp_path: Path) -> None:
    (parts / "artifact-1").rename(tmp_path / "missing")
    with pytest.raises(ValueError, match="only packages of"):
        combine(parts, tmp_path / "release")


@pytest.mark.parametrize("key", ["version", "commit", "repository", "run_id"])
def test_a_release_does_not_mix_origins(parts: Path, tmp_path: Path, key: str) -> None:
    path = parts / "artifact-2/PROVENANCE.json"
    path.write_text(json.dumps({**provenance("macos"), key: "another"}), encoding="utf-8")
    with pytest.raises(ValueError, match=f"macos has another {key}"):
        combine(parts, tmp_path / "release")


@pytest.mark.parametrize("change", ["content", "extra", "missing"])
def test_a_release_rejects_changed_files(parts: Path, tmp_path: Path, change: str) -> None:
    part = parts / "artifact-1"
    package = part / NAMES["linux"][0]
    if change == "content":
        package.write_bytes(b"another")
    elif change == "extra":
        (part / "extra.txt").write_bytes(b"")
    else:
        package.unlink()
    with pytest.raises(ValueError, match="of linux"):
        combine(parts, tmp_path / "release")
