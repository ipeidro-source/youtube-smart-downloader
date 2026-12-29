"""Check the final distribution's contents and hashes."""

import hashlib
import json
import re
import runpy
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


@pytest.mark.parametrize(
    ("kind", "name"), [("branch", None), ("tag", "v0.0.0"), ("tag", ""), (None, None)]
)
def test_release_requires_the_tag_of_the_project_version(
    monkeypatch: pytest.MonkeyPatch, kind: str | None, name: str | None
) -> None:
    tag = "v" + SCRIPT["load_release_metadata"](ROOT).version
    monkeypatch.setenv("GITHUB_REF_TYPE", "tag")
    monkeypatch.setenv("GITHUB_REF_NAME", tag)
    CHECK_RELEASE()
    monkeypatch.setenv("GITHUB_REF_TYPE", kind or "")
    monkeypatch.setenv("GITHUB_REF_NAME", tag if name is None else name)
    with pytest.raises(SystemExit):
        CHECK_RELEASE()
