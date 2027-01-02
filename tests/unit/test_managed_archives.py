"""Managed Deno and FFmpeg: archives with several files, from a local HTTP server."""

import hashlib
import io
import json
import os
import stat
import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from test_managed_tools import FakeGitHub, Managed, github, managed

from youtube_smart_downloader import managed_tools
from youtube_smart_downloader.engine import DownloadEngine
from youtube_smart_downloader.managed_tools import ManagedTool
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tool_releases import ManagedError, Release, published_sha256
from youtube_smart_downloader.tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Distribution,
    Source,
    SourceStore,
)
from youtube_smart_downloader.tools import SPECS, ToolPaths, ToolStatus

__all__ = ["github", "managed"]  # Fixtures shared with the yt-dlp tests.

DENO = Release("stable", "2.9.10", DENO_DISTRIBUTION)
FFMPEG = Release("stable", "n9.1-7-gb19b76de55", FFMPEG_DISTRIBUTION, "autobuild-2026-11-30-12-45")
NEWER_FFMPEG = Release("stable", "n9.1.1", FFMPEG_DISTRIBUTION, "autobuild-2026-12-30-12-45")


def files(release: Release) -> dict[str, bytes]:
    """Content of a synthetic archive; each program contains the version it reports."""
    if release.distribution is DENO_DISTRIBUTION:
        return {"deno.exe": f"deno {release.version} (stable)".encode()}
    root = release.file.removesuffix(".zip")
    return {
        f"{root}/LICENSE.txt": b"GPL",
        f"{root}/bin/ffmpeg.exe": f"ffmpeg version {release.version}-20261130 x".encode(),
        f"{root}/bin/ffprobe.exe": f"ffprobe version {release.version}-20261130 x".encode(),
        f"{root}/bin/ffplay.exe": b"not needed",
        f"{root}/bin/avcodec-63.dll": b"library",
        f"{root}/doc/ffmpeg.html": b"not needed",
    }


def archive(content: dict[str, bytes]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as target:
        for name, value in content.items():
            target.writestr(name, value)
    return data.getvalue()


def publish(github: FakeGitHub, release: Release, data: bytes) -> None:
    digest = hashlib.sha256(data).hexdigest()
    if release.distribution is DENO_DISTRIBUTION:
        sums = (
            f"\r\nAlgorithm : SHA256\r\nHash      : {digest.upper()}\r\n"
            f"Path      : C:\\build\\release\\{release.file}\r\n\r\n"
        )
    else:
        sums = f"{'0' * 64}  ffmpeg-master.zip\n{digest}  {release.file}\n"
    github.publish(release, data, sums)


def tool(managed: Managed, distribution: Distribution) -> ManagedTool:
    return ManagedTool(managed.manager, managed.client, distribution)


def check(managed: Managed, distribution: Distribution) -> list[ToolStatus]:
    state = managed.manager.store(distribution).load()
    return managed.manager.check_distribution(distribution, state, state.chosen)


def installed_ffmpeg(managed: Managed, github: FakeGitHub) -> Path:
    """Install FFmpeg and return its folder."""
    publish(github, FFMPEG, archive(files(FFMPEG)))
    ffmpeg = tool(managed, FFMPEG_DISTRIBUTION)
    return Path(ffmpeg.install(FFMPEG, Mock()).path).parent


def test_release_names_match_the_published_ones(windows: None) -> None:
    assert (DENO.repository, DENO.tag) == ("denoland/deno", "v2.9.10")
    assert DENO.file == "deno-x86_64-pc-windows-msvc.zip"
    assert DENO.checksums == "deno-x86_64-pc-windows-msvc.zip.sha256sum"
    assert (FFMPEG.repository, FFMPEG.tag) == (
        "FFmpeg-Builds/FFmpeg-Builds",
        "autobuild-2026-11-30-12-45",
    )
    assert FFMPEG.file == "ffmpeg-n9.1-7-gb19b76de55-win64-gpl-shared-9.1.zip"
    assert NEWER_FFMPEG.file == "ffmpeg-n9.1.1-win64-gpl-shared-9.1.zip"
    assert FFMPEG.checksums == "checksums.sha256"


@pytest.mark.parametrize("release", [DENO, FFMPEG])
def test_archive_is_installed_and_activated(
    managed: Managed, github: FakeGitHub, release: Release
) -> None:
    publish(github, release, archive(files(release)))
    installed = tool(managed, release.distribution).install(release, Mock())
    assert installed.origin == "managed" and installed.version == release.version
    statuses = check(managed, release.distribution)
    assert all(s.usable and s.origin == "managed" for s in statuses)
    assert [Path(s.path).name for s in statuses] == list(release.distribution.executables)
    assert all(os.path.isabs(s.path) for s in statuses)
    # The other tools do not change.
    assert managed.store.load().chosen == Source("path")


def test_only_the_needed_files_are_extracted(managed: Managed, github: FakeGitHub) -> None:
    folder = installed_ffmpeg(managed, github)
    assert sorted(p.name for p in folder.iterdir()) == [
        "LICENSE.txt",
        "avcodec-63.dll",
        "ffmpeg.exe",
        "ffprobe.exe",
    ]
    assert sorted(p.name for p in folder.parent.iterdir()) == [folder.name, "state.json"]


@pytest.mark.parametrize(
    "change,message",
    [
        ({"../evil.dll": b"x"}, "unsafe path"),
        ({"/evil.dll": b"x"}, "unsafe path"),
        ({"C:/evil.dll": b"x"}, "unsafe path"),
        ({"other/bin/ffmpeg.exe": b"x"}, "repeated"),
    ],
)
def test_unexpected_archive_is_discarded(
    managed: Managed, github: FakeGitHub, change: dict[str, bytes], message: str
) -> None:
    publish(github, FFMPEG, archive(files(FFMPEG) | change))
    with pytest.raises(ManagedError, match=message):
        tool(managed, FFMPEG_DISTRIBUTION).install(FFMPEG, Mock())
    store = managed.manager.store(FFMPEG_DISTRIBUTION)
    assert list(store.folder.iterdir()) == [] and managed.executed == []


def test_archive_without_a_program_is_discarded(managed: Managed, github: FakeGitHub) -> None:
    content = {k: v for k, v in files(FFMPEG).items() if not k.endswith("ffprobe.exe")}
    publish(github, FFMPEG, archive(content))
    with pytest.raises(ManagedError, match="expected files"):
        tool(managed, FFMPEG_DISTRIBUTION).install(FFMPEG, Mock())
    assert managed.executed == []


def test_oversized_or_corrupt_archive_is_discarded(
    managed: Managed, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    deno = tool(managed, DENO_DISTRIBUTION)
    publish(github, DENO, b"not an archive")
    with pytest.raises(ManagedError, match="cannot be read"):
        deno.install(DENO, Mock())
    publish(github, DENO, archive(files(DENO)))
    monkeypatch.setattr(managed_tools, "UNPACKED_LIMIT_BYTES", 5)
    with pytest.raises(ManagedError, match="larger"):
        deno.install(DENO, Mock())
    assert managed.executed == [] and list(deno.store.folder.iterdir()) == []


def test_different_checksum_is_discarded_before_unpacking(
    managed: Managed, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    unpack = Mock()
    monkeypatch.setattr(managed_tools, "extract", unpack)
    github.publish(FFMPEG, archive(files(FFMPEG)), f"{'0' * 64}  {FFMPEG.file}\n")
    with pytest.raises(ManagedError, match="checksum"):
        tool(managed, FFMPEG_DISTRIBUTION).install(FFMPEG, Mock())
    unpack.assert_not_called()


@pytest.mark.parametrize("name", ["ffmpeg.exe", "ffprobe.exe"])
def test_every_program_must_report_the_version(
    managed: Managed, github: FakeGitHub, name: str
) -> None:
    content = files(FFMPEG)
    path = next(key for key in content if key.endswith(name))
    content[path] = f"{name.removesuffix('.exe')} version n9.1-70-gb19b76de55 x".encode()
    publish(github, FFMPEG, archive(content))
    with pytest.raises(ManagedError, match="different version"):
        tool(managed, FFMPEG_DISTRIBUTION).install(FFMPEG, Mock())


def test_failed_update_keeps_the_active_version(managed: Managed, github: FakeGitHub) -> None:
    folder = installed_ffmpeg(managed, github)
    ffmpeg = tool(managed, FFMPEG_DISTRIBUTION)
    publish(github, NEWER_FFMPEG, archive({}))
    with pytest.raises(ManagedError):
        ffmpeg.install(NEWER_FFMPEG, Mock())
    managed.manager.runner.cancel_event.set()
    with pytest.raises(Cancelled):
        ffmpeg.install(NEWER_FFMPEG, Mock())
    managed.manager.runner.cancel_event.clear()
    assert all(s.usable for s in check(managed, FFMPEG_DISTRIBUTION))
    assert sorted(p.name for p in folder.parent.iterdir()) == [folder.name, "state.json"]


def test_ffmpeg_and_ffprobe_go_back_together(managed: Managed, github: FakeGitHub) -> None:
    installed_ffmpeg(managed, github)
    publish(github, NEWER_FFMPEG, archive(files(NEWER_FFMPEG)))
    ffmpeg = tool(managed, FFMPEG_DISTRIBUTION)
    ffmpeg.install(NEWER_FFMPEG, Mock())
    github.requests.clear()
    ffmpeg.go_back()
    assert {s.version for s in check(managed, FFMPEG_DISTRIBUTION)} == {
        f"{FFMPEG.version}-20261130"
    }
    assert github.requests == []


@pytest.mark.parametrize("name", ["ffprobe.exe", "avcodec-63.dll", "LICENSE.txt"])
@pytest.mark.parametrize("missing", [False, True])
def test_any_changed_or_missing_file_blocks_both_programs(
    managed: Managed, github: FakeGitHub, name: str, missing: bool
) -> None:
    path = installed_ffmpeg(managed, github) / name
    if missing:
        path.unlink()
    else:
        path.write_bytes(b"altered")
    managed.executed.clear()
    statuses = check(managed, FFMPEG_DISTRIBUTION)
    assert [s.damaged for s in statuses] == [True, True]
    assert managed.executed == []
    assert str(path.parent) not in statuses[0].error


def test_added_library_blocks_the_tool(managed: Managed, github: FakeGitHub) -> None:
    folder = installed_ffmpeg(managed, github)
    for name in ("desktop.ini", ".DS_Store"):
        (folder / name).write_bytes(b"")
    assert all(s.usable for s in check(managed, FFMPEG_DISTRIBUTION))
    (folder / "version.dll").write_bytes(b"planted")
    managed.executed.clear()
    statuses = check(managed, FFMPEG_DISTRIBUTION)
    assert all("changed after installation" in s.error for s in statuses)
    assert managed.executed == []


def test_damaged_archive_copy_is_reinstalled(managed: Managed, github: FakeGitHub) -> None:
    folder = installed_ffmpeg(managed, github)
    (folder / "version.dll").write_bytes(b"planted")
    tool(managed, FFMPEG_DISTRIBUTION).install(FFMPEG, Mock())
    assert all(s.usable for s in check(managed, FFMPEG_DISTRIBUTION))
    assert not (folder / "version.dll").exists()


@pytest.mark.parametrize(
    "release", [Release("stable", "N-129410-g7deb6639f9", FFMPEG_DISTRIBUTION, "x"), DENO]
)
def test_unknown_version_or_other_tool_is_rejected(
    managed: Managed, github: FakeGitHub, release: Release
) -> None:
    with pytest.raises((ManagedError, ValueError)):
        tool(managed, FFMPEG_DISTRIBUTION).install(release, Mock())
    assert github.requests == []


def test_checksum_formats() -> None:
    digest = "AB" * 32
    fields = f"Algorithm : SHA256\nHash      : {digest}\nPath      : C:\\a\\deno.zip\n"
    assert published_sha256(fields, "deno.zip") == [digest.lower()]
    assert published_sha256(fields, "other.zip") == []
    assert published_sha256(fields.replace("SHA256", "MD5"), "deno.zip") == []
    assert published_sha256(f"{digest}  deno.zip\n", "deno.zip") == [digest.lower()]
    assert published_sha256(f"{digest}  ./deno.zip\n", "deno.zip") == [digest.lower()]
    assert published_sha256(f"{digest}  bin/deno.zip\n", "deno.zip") == []
    assert published_sha256(f"{digest[1:]}  deno.zip\n", "deno.zip") == []


# State written by version 0.3


def test_state_of_version_0_3_is_still_valid(managed: Managed) -> None:
    content = b"2026.12.12"
    folder = managed.store.folder / "stable-2026.12.12"
    folder.mkdir(parents=True)
    (folder / "yt-dlp.exe").write_bytes(content)
    state = {
        "schema": 1,
        "chosen": {"kind": "managed", "channel": "stable", "version": "2026.12.12"},
        "previous": {"kind": "winget", "channel": None, "version": ""},
        "copies": [
            {
                "channel": "stable",
                "version": "2026.12.12",
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ],
    }
    managed.store.state_path.write_text(json.dumps(state), encoding="utf-8")
    (status,) = check(managed, YT_DLP_DISTRIBUTION)
    assert status.usable and status.origin == "managed"
    # Going back rewrites the record in the new format without losing the copy.
    managed.go_back()
    managed.go_back()
    assert json.loads(managed.store.state_path.read_text(encoding="utf-8"))["schema"] == 2
    assert check(managed, YT_DLP_DISTRIBUTION)[0].usable


@pytest.mark.parametrize("name", ["../x", "a/b", "a\\b", "..", ""])
def test_recorded_names_cannot_leave_the_folder(tmp_path: Path, name: str) -> None:
    store = SourceStore(DENO_DISTRIBUTION, tmp_path)
    store.folder.mkdir()
    chosen = {"kind": "managed", "channel": "stable", "version": "2.9.10"}
    copy = {
        "channel": "stable",
        "version": "2.9.10",
        "files": {"deno.exe": "0" * 64, name: "0" * 64},
    }
    state = {"schema": 2, "chosen": chosen, "previous": None, "copies": [copy]}
    store.state_path.write_text(json.dumps(state), encoding="utf-8")
    assert store.load().chosen == Source("managed")


# Absolute paths


def engine(tools: ToolPaths) -> DownloadEngine:
    result = DownloadEngine(Mock(), Mock(), tools=tools)
    result.runner.run = Mock(return_value="{}")  # type: ignore[method-assign]
    return result


def command(engine: DownloadEngine) -> list[str]:
    engine._run(["--version"])
    result: list[str] = engine.runner.run.call_args.args[0]  # type: ignore[attr-defined]
    return result


def test_yt_dlp_receives_the_resolved_tools(tmp_path: Path) -> None:
    folder = tmp_path / "with space"
    tools = ToolPaths(
        "/a/yt-dlp", str(folder / "ffmpeg"), str(folder / "ffprobe"), str(folder / "deno")
    )
    arguments = command(engine(tools))
    assert arguments[arguments.index("--ffmpeg-location") + 1] == tools.ffmpeg
    assert arguments[arguments.index("--js-runtimes") + 1] == f"deno:{tools.deno}"


def test_ffmpeg_and_ffprobe_in_separate_folders_are_left_to_path() -> None:
    arguments = command(engine(ToolPaths("/a/yt-dlp", "/b/ffmpeg", "/c/ffprobe")))
    assert "--ffmpeg-location" not in arguments and "--js-runtimes" not in arguments


def test_active_tools_do_not_need_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    statuses = []
    for spec in SPECS:
        path = tmp_path / spec.name
        path.write_bytes(b"")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        statuses.append(ToolStatus(spec, path=str(path), version="1"))
    tools = ToolPaths.active(statuses)
    assert engine(tools).missing_tools() == []
    Path(tools.ffprobe).unlink()
    assert engine(tools).missing_tools() == ["ffprobe"]


def test_media_is_verified_with_the_resolved_ffprobe(tmp_path: Path) -> None:
    media = tmp_path / "media.mp4"
    media.write_bytes(b"x")
    job = engine(ToolPaths(ffprobe="/tools/ffprobe"))
    run: Any = job.runner.run
    with pytest.raises(RuntimeError):
        job._verify_media(media, 10)
    assert run.call_args.args[0][0] == "/tools/ffprobe"
