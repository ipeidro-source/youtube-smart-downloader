"""Check the final distribution's contents and hashes."""

import hashlib
import json
import re
import runpy
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

from youtube_smart_downloader.tool_releases import (
    APPLICATION_DISTRIBUTION,
    Release,
    published_sha256,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(ROOT / "scripts/package_release.py"))
PACKAGE_RELEASE = SCRIPT["package_release"]
CHECK_RELEASE = runpy.run_path(str(ROOT / "scripts/check_release.py"))["main"]
VERSION = SCRIPT["load_release_metadata"](ROOT).version
TAG = f"v{VERSION}"
PROVENANCE = {"version": "1.2.3", "commit": "0" * 40, "run_id": None}
FILES = (
    "YouTubeSmartDownloader.exe",
    "LICENSE.txt",
    "THIRD_PARTY_NOTICES.txt",
    "THIRD_PARTY_COMPONENTS.json",
    "THIRD_PARTY.md",
    "PRIVACY.md",
    "UNINSTALL.md",
)


def test_portable_package_preserves_final_executable_and_publishes_matching_hashes(
    tmp_path: Path,
) -> None:
    final_binary = b"final executable content\0\xff"
    for name in FILES:
        (tmp_path / name).write_bytes(final_binary if name.endswith(".exe") else name.encode())
    bundle, checksums = PACKAGE_RELEASE(tmp_path, "1.2.3", PROVENANCE)
    with ZipFile(bundle) as archive:
        assert set(archive.namelist()) == set(FILES)
        assert archive.read("YouTubeSmartDownloader.exe") == final_binary
    for line in checksums.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ")
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    assert len(checksums.read_text().splitlines()) == 3
    assert json.loads((tmp_path / "PROVENANCE.json").read_text(encoding="utf-8")) == PROVENANCE
    # Installed versions read this file to verify their update.
    application = Release("stable", "1.2.3", APPLICATION_DISTRIBUTION)
    assert checksums.name == application.checksums
    assert published_sha256(checksums.read_text(encoding="utf-8"), application.file) == [
        hashlib.sha256(final_binary).hexdigest()
    ]
    # sha256sum on Linux rejects CRLF, and the release workflow uses it.
    assert b"\r" not in checksums.read_bytes()


def test_packaging_refuses_distribution_missing_license_notices(tmp_path: Path) -> None:
    (tmp_path / "YouTubeSmartDownloader.exe").write_bytes(b"binary")
    with pytest.raises(ValueError, match="Missing release file: LICENSE.txt"):
        PACKAGE_RELEASE(tmp_path, "1.2.3", PROVENANCE)
    assert not list(tmp_path.glob("*.zip"))


def test_provenance_identifies_commit_run_and_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    provenance = SCRIPT["build_provenance"](ROOT, "1.2.3")
    assert re.fullmatch(r"[0-9a-f]{40}", provenance["commit"])
    assert provenance["run_id"] == "42"
    assert provenance["uv"] == (ROOT / "tools/uv/version").read_text().strip()
    assert provenance["python"] and provenance["pyinstaller"]


def git(*arguments: str) -> str:
    """Run Git in the current directory with a synthetic identity."""
    identity = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
    settings = ("-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false")
    return subprocess.check_output(["git", *identity, *settings, *arguments], text=True).strip()


@pytest.fixture
def release_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Simulate "Run workflow" on main, with a local remote that has two commits and no tags."""
    monkeypatch.chdir(tmp_path)
    git("init", "--quiet")
    git("remote", "add", "origin", str(tmp_path))
    git("commit", "--quiet", "--allow-empty", "--message", "first")
    git("commit", "--quiet", "--allow-empty", "--message", "second")
    output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_SHA", git("rev-parse", "HEAD"))
    monkeypatch.setenv("RELEASE_VERSION", VERSION)
    set_published(monkeypatch, "v0.0.1")
    return output


def set_published(monkeypatch: pytest.MonkeyPatch, *tags: str) -> None:
    monkeypatch.setitem(CHECK_RELEASE.__globals__, "published_tags", lambda: list(tags))


def test_release_runs_on_main_without_a_tag(release_run: Path) -> None:
    CHECK_RELEASE()
    assert release_run.read_text(encoding="utf-8") == f"tag={TAG}\n"


@pytest.mark.parametrize("annotated", [True, False])
@pytest.mark.parametrize("event", ["push", "workflow_dispatch"])
def test_release_runs_on_the_tag_of_the_project_version(
    release_run: Path, monkeypatch: pytest.MonkeyPatch, event: str, annotated: bool
) -> None:
    git("tag", *(["--annotate", "--message", "release"] if annotated else []), TAG)
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_REF", f"refs/tags/{TAG}")
    monkeypatch.setenv("RELEASE_VERSION", "" if event == "push" else VERSION)
    CHECK_RELEASE()
    assert release_run.read_text(encoding="utf-8") == f"tag={TAG}\n"


def test_failed_release_can_run_again_on_main_with_its_tag(release_run: Path) -> None:
    git("tag", TAG)
    CHECK_RELEASE()
    assert release_run.is_file()


@pytest.mark.parametrize("requested", ["", "0.0.0", TAG, f"{VERSION}\n", f"{VERSION}; exit 0"])
def test_release_rejects_another_version(
    release_run: Path, monkeypatch: pytest.MonkeyPatch, requested: str
) -> None:
    monkeypatch.setenv("RELEASE_VERSION", requested)
    with pytest.raises(SystemExit, match="is not the project one"):
        CHECK_RELEASE()
    assert not release_run.exists()


@pytest.mark.parametrize("ref", ["", "refs/heads/other", f"refs/heads/{TAG}", "refs/tags/v0.0.0"])
def test_release_rejects_other_branches_and_tags(
    release_run: Path, monkeypatch: pytest.MonkeyPatch, ref: str
) -> None:
    monkeypatch.setenv("GITHUB_REF", ref)
    with pytest.raises(SystemExit, match="must run on main or on the tag"):
        CHECK_RELEASE()
    assert not release_run.exists()


def test_release_rejects_a_published_version(
    release_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git("tag", TAG)
    set_published(monkeypatch, "v0.0.1", TAG)
    with pytest.raises(SystemExit, match="create a new version"):
        CHECK_RELEASE()
    assert not release_run.exists()


@pytest.mark.parametrize("annotated", [True, False])
def test_release_rejects_a_tag_on_another_commit(release_run: Path, annotated: bool) -> None:
    git("tag", *(["--annotate", "--message", "release"] if annotated else []), TAG, "HEAD~1")
    with pytest.raises(SystemExit, match="another commit"):
        CHECK_RELEASE()
    assert not release_run.exists()


def test_release_stops_if_its_pushed_tag_was_deleted(
    release_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_REF", f"refs/tags/{TAG}")
    with pytest.raises(SystemExit, match="was deleted"):
        CHECK_RELEASE()
    assert not release_run.exists()


def test_release_stops_if_the_remote_cannot_be_read(release_run: Path) -> None:
    git("remote", "set-url", "origin", str(release_run.parent / "missing"))
    with pytest.raises(subprocess.CalledProcessError):
        CHECK_RELEASE()
    assert not release_run.exists()
