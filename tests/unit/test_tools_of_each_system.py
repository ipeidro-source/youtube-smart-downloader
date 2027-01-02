"""Files of the tools on each system and processor. They do not depend on the one of the tests."""

import hashlib
import io
import json
import os
import platform
import stat
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from test_managed_tools import FakeGitHub, Managed, entry, github, managed

from youtube_smart_downloader import managed_tools, platforms
from youtube_smart_downloader.managed_tools import ManagedTool
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.tool_releases import ManagedError, Release, ReleaseCatalog
from youtube_smart_downloader.tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Distribution,
)
from youtube_smart_downloader.tool_updates import find_releases
from youtube_smart_downloader.tools import SPECS, ToolStatus

__all__ = ["github", "managed"]

BUILD = "autobuild-2027-01-01-12-45"
LINUX_FFMPEG = Release("stable", "n9.1-71-g6642cd76fc", FFMPEG_DISTRIBUTION, BUILD)
MACOS_FFMPEG = Release("stable", "9.1", FFMPEG_DISTRIBUTION)
DENO = Release("stable", "2.9.10", DENO_DISTRIBUTION)
YT_DLP = Release("stable", "2026.12.12")

# Content of an entry, or the type and target of a link or special file.
Content = bytes | tuple[bytes, str]


def use(monkeypatch: pytest.MonkeyPatch, system: System) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: "arm64" if system == "macos" else "x86_64")


def files(release: Release) -> list[tuple[str, Content]]:
    """Entries of a synthetic archive, whose programs contain what they report."""
    if release.distribution is DENO_DISTRIBUTION:
        return [(DENO_DISTRIBUTION.executables[0], b"deno 2.9.10 (stable)")]
    if release is MACOS_FFMPEG:
        return [
            (f"{name}-9.1-macos-arm64", f"{name} version 9.1-jauderho/ffmpeg4apple x".encode())
            for name in ("ffmpeg", "ffplay", "ffprobe")
        ]
    root = release.file.removesuffix(".tar.xz")
    return [
        (f"{root}/LICENSE.txt", b"GPL"),
        (f"{root}/man/latest", (tarfile.SYMTYPE, "../../outside")),
        *(
            (f"{root}/bin/{name}", f"{name} version {release.version}-20270101 x".encode())
            for name in ("ffmpeg", "ffplay", "ffprobe")
        ),
    ]


def archive(release: Release, entries: list[tuple[str, Content]]) -> bytes:
    data = io.BytesIO()
    if release.file.endswith(".zip"):
        with zipfile.ZipFile(data, "w") as target:
            for name, content in entries:
                info = zipfile.ZipInfo(name)
                if isinstance(content, tuple):
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    content = content[1].encode()
                target.writestr(info, content)
        return data.getvalue()
    mode: Any = "w:xz" if release.file.endswith(".xz") else "w:gz"
    with tarfile.open(fileobj=data, mode=mode) as tar:
        for name, content in entries:
            member = tarfile.TarInfo(name)
            # Neither the permissions nor the owner of the archive are used.
            member.mode, member.uid = 0o4666, 12345
            if isinstance(content, tuple):
                member.type, member.linkname = content
                tar.addfile(member)
            else:
                member.size = len(content)
                tar.addfile(member, io.BytesIO(content))
    return data.getvalue()


def publish(github: FakeGitHub, release: Release, data: bytes) -> None:
    prefix = "./" if release is MACOS_FFMPEG else ""
    digest = hashlib.sha256(data).hexdigest()
    github.publish(release, data, f"{'0' * 64}  other\n{digest}  {prefix}{release.file}\n")


def installed(managed: Managed, github: FakeGitHub, release: Release, data: bytes) -> ToolStatus:
    publish(github, release, data)
    tool = ManagedTool(managed.manager, managed.client, release.distribution)
    return tool.install(release, Mock())


def assert_nothing_stored(managed: Managed, distribution: Distribution) -> None:
    store = managed.manager.store(distribution)
    assert list(store.folder.iterdir()) == [] and managed.executed == []


# Names


@pytest.mark.parametrize(
    "system,yt_dlp,deno,ffmpeg",
    [
        ("windows", "yt-dlp.exe", "deno-x86_64-pc-windows-msvc.zip", "win64-gpl-shared-9.1.zip"),
        ("linux", "yt-dlp_linux", "deno-x86_64-unknown-linux-gnu.zip", "linux64-gpl-9.1.tar.xz"),
        ("macos", "yt-dlp_macos", "deno-aarch64-apple-darwin.zip", "macos-arm64.tar.gz"),
    ],
)
def test_files_published_for_each_system(
    monkeypatch: pytest.MonkeyPatch, system: System, yt_dlp: str, deno: str, ffmpeg: str
) -> None:
    use(monkeypatch, system)
    release = MACOS_FFMPEG if system == "macos" else LINUX_FFMPEG
    assert (YT_DLP.file, YT_DLP.checksums) == (yt_dlp, "SHA2-256SUMS")
    assert (DENO.file, DENO.checksums) == (deno, f"{deno}.sha256sum")
    assert release.file == f"ffmpeg-{release.version}-{ffmpeg}"
    expected = (
        ("jauderho/ffmpeg4apple", "9.1", "SHA256SUMS.txt")
        if system == "macos"
        else ("FFmpeg-Builds/FFmpeg-Builds", BUILD, "checksums.sha256")
    )
    assert (release.repository, release.tag, release.checksums) == expected
    suffix = ".exe" if system == "windows" else ""
    programs = [name for spec in SPECS[:3:2] for name in spec.distribution.executables]
    assert programs == [name + suffix for name in ("yt-dlp", "ffmpeg", "ffprobe")]


@pytest.mark.parametrize(
    "system,machine,expected",
    [
        ("windows", "AMD64", True),
        ("windows", "ARM64", True),
        ("linux", "x86_64", True),
        ("linux", "aarch64", False),
        ("macos", "arm64", True),
        ("macos", "x86_64", False),
    ],
)
def test_computers_with_downloads(
    monkeypatch: pytest.MonkeyPatch, system: System, machine: str, expected: bool
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    assert platforms.can_download_tools() is expected


def test_updates_are_not_queried_on_a_computer_without_downloads(
    monkeypatch: pytest.MonkeyPatch, managed: Managed, github: FakeGitHub, tmp_path: Path
) -> None:
    status = managed.install(YT_DLP, Mock())
    github.requests.clear()
    monkeypatch.setattr(platforms, "can_download_tools", lambda: False)
    (found,) = find_releases([status], ReleaseCatalog(managed.client, tmp_path / "cache.json"))
    assert found.update == "unknown" and github.requests == []


# Installation


@pytest.mark.parametrize(
    "system,release",
    [
        ("linux", YT_DLP),
        ("linux", DENO),
        ("linux", LINUX_FFMPEG),
        ("macos", YT_DLP),
        ("macos", DENO),
        ("macos", MACOS_FFMPEG),
    ],
)
def test_tool_is_stored_ready_to_run(
    monkeypatch: pytest.MonkeyPatch,
    managed: Managed,
    github: FakeGitHub,
    system: System,
    release: Release,
) -> None:
    use(monkeypatch, system)
    distribution = release.distribution
    data = (
        release.version.encode()
        if distribution is YT_DLP_DISTRIBUTION
        else archive(release, files(release))
    )
    status = installed(managed, github, release, data)
    assert release.reported_by(status.version.split(" ")[0]) or status.version == release.version
    store = managed.manager.store(distribution)
    statuses = managed.manager.check_distribution(distribution, store.load(), status.source)
    assert all(s.usable and s.origin == "managed" for s in statuses)
    folder = Path(status.path).parent
    names = {path.name for path in folder.iterdir()}
    assert names - {"LICENSE.txt"} == set(distribution.programs)
    if sys.platform != "win32":
        for path in folder.iterdir():
            expected = 0o755 if path.name in distribution.programs else 0o644
            assert stat.S_IMODE(path.stat().st_mode) == expected
        for path in (folder, store.folder, store.folder.parent):
            assert not path.stat().st_mode & 0o022


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no umask")
def test_folders_are_private_with_a_permissive_umask(tmp_path: Path) -> None:
    previous = os.umask(0)
    try:
        platforms.create_folder(tmp_path / "one" / "two")
    finally:
        os.umask(previous)
    for path in (tmp_path / "one", tmp_path / "one" / "two"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o755


@pytest.mark.parametrize("system", ["linux", "macos"])
def test_every_tool_must_report_the_complete_version(
    monkeypatch: pytest.MonkeyPatch, managed: Managed, github: FakeGitHub, system: System
) -> None:
    use(monkeypatch, system)
    release = MACOS_FFMPEG if system == "macos" else LINUX_FFMPEG
    entries = [
        (name, b"ffprobe version 9.1 x" if "ffprobe" in name else content)
        for name, content in files(release)
    ]
    with pytest.raises(ManagedError, match="different version"):
        installed(managed, github, release, archive(release, entries))
    assert list(managed.manager.store(FFMPEG_DISTRIBUTION).folder.iterdir()) == []


# Unsafe archives


ARCHIVES = [("linux", LINUX_FFMPEG), ("macos", MACOS_FFMPEG), ("linux", DENO), ("macos", DENO)]
LINKS: list[Content] = [
    (tarfile.SYMTYPE, "/bin/sh"),
    (tarfile.LNKTYPE, "x"),
    (tarfile.FIFOTYPE, ""),
]


@pytest.mark.parametrize("system,release", ARCHIVES)
@pytest.mark.parametrize("content", LINKS)
def test_program_that_is_not_a_normal_file_is_discarded(
    monkeypatch: pytest.MonkeyPatch,
    managed: Managed,
    github: FakeGitHub,
    system: System,
    release: Release,
    content: Content,
) -> None:
    use(monkeypatch, system)
    entries = files(release)
    entries[-1] = (entries[-1][0], content)
    with pytest.raises(ManagedError, match="not as a normal file"):
        installed(managed, github, release, archive(release, entries))
    assert_nothing_stored(managed, release.distribution)


@pytest.mark.parametrize("system,release", ARCHIVES)
@pytest.mark.parametrize(
    "extra,message",
    [
        ("../evil", "unsafe path"),
        ("/evil", "unsafe path"),
        ("repeated", "repeated"),
        ("missing", "expected files"),
        ("large", "larger"),
        ("truncated", "cannot be read|expected files"),
        ("other format", "cannot be read"),
    ],
)
def test_unexpected_archive_is_discarded(
    monkeypatch: pytest.MonkeyPatch,
    managed: Managed,
    github: FakeGitHub,
    system: System,
    release: Release,
    extra: str,
    message: str,
) -> None:
    use(monkeypatch, system)
    entries = files(release)
    if extra.endswith("evil"):
        entries.append((extra, b"x"))
    elif extra == "repeated":
        entries.append(entries[-1])
    elif extra == "missing":
        entries.pop()
    elif extra == "large":
        monkeypatch.setattr(managed_tools, "UNPACKED_LIMIT_BYTES", 5)
    data = archive(release, entries)
    if extra == "truncated":
        data = data[: len(data) // 2]
    elif extra == "other format":
        data = b"not an archive"
    with pytest.raises(ManagedError, match=message):
        installed(managed, github, release, data)
    assert_nothing_stored(managed, release.distribution)


# Discovery


def macos_files(version: str) -> list[str]:
    return [f"ffmpeg-{version}-macos-arm64.tar.gz", "SHA256SUMS.txt"]


def test_ffmpeg_for_macos_is_the_highest_immutable_version(
    monkeypatch: pytest.MonkeyPatch, managed: Managed, github: FakeGitHub, tmp_path: Path
) -> None:
    use(monkeypatch, "macos")
    github.releases = [
        entry("8.1.4", macos_files("8.1.4"), days=4, immutable=True),
        entry("9.2", macos_files("9.2"), days=5, immutable=False),
        entry("9.3", macos_files("9.3"), days=5),
        entry("9.1", macos_files("9.1"), days=40, immutable=True),
        entry("9.4", macos_files("9.4"), days=1, immutable=True),
    ]
    catalog = ReleaseCatalog(managed.client, tmp_path / "cache.json")
    for _ in range(2):  # The second one is read from the cache.
        found = catalog.required(FFMPEG_DISTRIBUTION)
        assert found == MACOS_FFMPEG and found.title == "FFmpeg 9.1"
    assert github.requests == ["/api/repos/jauderho/ffmpeg4apple/releases?per_page=10"]


def test_ffmpeg_for_linux_is_the_static_one(
    monkeypatch: pytest.MonkeyPatch, managed: Managed, github: FakeGitHub, tmp_path: Path
) -> None:
    use(monkeypatch, "linux")
    names = [
        f"ffmpeg-{version}-{variant}"
        for version, branch in (("n8.1.3-9-gaaaaaaaaaa", "8.1"), (LINUX_FFMPEG.version, "9.1"))
        for variant in (
            f"linux64-gpl-{branch}.tar.xz",
            f"linux64-gpl-shared-{branch}.tar.xz",
            f"linuxarm64-gpl-{branch}.tar.xz",
            f"win64-gpl-shared-{branch}.zip",
        )
    ]
    github.releases = [
        entry("latest", [*names, "checksums.sha256"]),
        entry(BUILD, [*names, "checksums.sha256"]),
    ]
    found = ReleaseCatalog(managed.client, tmp_path / "cache.json").required(FFMPEG_DISTRIBUTION)
    assert found == LINUX_FFMPEG


# Copies of version 0.5.0 on Windows


def test_windows_copies_of_version_0_5_0_are_still_valid(
    managed: Managed, github: FakeGitHub
) -> None:
    version = "n9.1-7-gb19b76de55"
    store = managed.manager.store(FFMPEG_DISTRIBUTION)
    folder = store.folder / f"stable-{version}"
    folder.mkdir(parents=True)
    content = {
        "LICENSE.txt": b"GPL",
        "avcodec-63.dll": b"library",
        "ffmpeg.exe": f"ffmpeg version {version}-20261130 x".encode(),
        "ffprobe.exe": f"ffprobe version {version}-20261130 x".encode(),
    }
    for name, data in content.items():
        (folder / name).write_bytes(data)
    state = {
        "schema": 2,
        "chosen": {"kind": "managed", "channel": "stable", "version": version},
        "previous": {"kind": "path", "channel": None, "version": ""},
        "copies": [
            {
                "channel": "stable",
                "version": version,
                "files": {n: hashlib.sha256(data).hexdigest() for n, data in content.items()},
            }
        ],
    }
    store.state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    loaded = store.load()
    statuses = managed.manager.check_distribution(FFMPEG_DISTRIBUTION, loaded, loaded.chosen)
    assert all(s.usable and s.origin == "managed" for s in statuses)
    assert loaded.previous is not None and loaded.previous.kind == "path"
    assert github.requests == []
