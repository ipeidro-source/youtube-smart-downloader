"""Publication of finished files, with a simulated disk without hard links."""

import errno
import os
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.storage import publish_file

WITHOUT_LINKS = [errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS]


@pytest.fixture
def files(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "staged"
    source.write_bytes(b"complete")
    return source, tmp_path / "final.mkv"


@pytest.fixture(params=["hard links", *WITHOUT_LINKS])
def disk(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A disk with hard links, and others that reject them in different ways."""
    if request.param == "hard links":
        return
    if os.name == "nt":
        pytest.skip("Windows does not use hard links")
    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(request.param, "No hard links")))


def test_file_is_published_complete(disk: None, files: tuple[Path, Path]) -> None:
    source, destination = files
    publish_file(source, destination)
    assert destination.read_bytes() == b"complete" and not source.exists()


@pytest.mark.parametrize("content", [b"user file", b""])
def test_existing_file_never_changes(disk: None, files: tuple[Path, Path], content: bytes) -> None:
    source, destination = files
    destination.write_bytes(content)
    with pytest.raises(FileExistsError):
        publish_file(source, destination)
    assert destination.read_bytes() == content and source.read_bytes() == b"complete"


@pytest.mark.skipif(os.name == "nt", reason="Windows does not use hard links")
def test_failure_without_hard_links_keeps_the_work(
    files: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, destination = files

    def fail(path: Path, target: Path) -> Any:
        assert path == source and target.read_bytes() == b""
        raise OSError(errno.EIO, "Synthetic failure")

    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(errno.EPERM, "No hard links")))
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="Synthetic failure"):
        publish_file(source, destination)
    assert not destination.exists() and source.read_bytes() == b"complete"


@pytest.mark.skipif(os.name == "nt", reason="Windows does not use hard links")
def test_other_errors_do_not_try_another_way(
    files: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    source, destination = files
    monkeypatch.setattr(os, "link", Mock(side_effect=OSError(errno.ENOSPC, "Disk full")))
    with pytest.raises(OSError, match="Disk full"):
        publish_file(source, destination)
    assert not destination.exists() and source.exists()
