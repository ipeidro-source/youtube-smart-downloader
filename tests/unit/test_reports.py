"""The report files of the sessions."""

import copy
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import engine as engine_module
from youtube_smart_downloader.core import AUDIO, SUBTITLES, VIDEO, Preferences
from youtube_smart_downloader.engine import Cancelled, DownloadEngine
from youtube_smart_downloader.storage import create_report_file

URL = "https://www.youtube.com/watch?v=abcdefghijk"
OTHER_URL = "https://www.youtube.com/watch?v=12345678901"
STARTED = datetime(2026, 12, 29, 9, 15, 30)
NAME = "download-report 2026-12-29 09-15-30"
PREFERENCES = Preferences(video_pause_seconds=0, playlist_subfolder=False)


@pytest.fixture
def new_engine(monkeypatch: pytest.MonkeyPatch) -> Callable[[], DownloadEngine]:
    """Create engines whose videos are not available, at a fixed local time."""
    clock = Mock()
    clock.now.return_value.astimezone.return_value = STARTED
    monkeypatch.setattr(engine_module, "datetime", clock)

    def create() -> DownloadEngine:
        instance = DownloadEngine(Mock(), Mock())
        monkeypatch.setattr(instance, "missing_tools", lambda: [])
        monkeypatch.setattr(instance, "_metadata", Mock(side_effect=RuntimeError("Unavailable")))
        return instance

    return create


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def test_name_has_the_start_and_never_uses_an_existing_file(tmp_path: Path) -> None:
    folder = tmp_path / "download-reports"
    folder.mkdir()
    (folder / f"{NAME}.json").write_text("mine", encoding="utf-8")
    paths = [create_report_file(tmp_path, STARTED) for _ in range(2)]
    assert paths == [folder / f"{NAME} (2).json", folder / f"{NAME} (3).json"]
    assert all(path.is_file() for path in paths)
    assert (folder / f"{NAME}.json").read_text(encoding="utf-8") == "mine"


def test_name_uses_the_local_time_of_the_start(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    instance = DownloadEngine(Mock(), Mock())
    monkeypatch.setattr(instance, "missing_tools", lambda: ["fixture"])
    before = datetime.now().replace(microsecond=0)
    with pytest.raises(RuntimeError):
        instance.download(URL, tmp_path, False, PREFERENCES)
    after = datetime.now()
    assert instance.report
    name = Path(instance.report["report_path"]).name
    assert before <= datetime.strptime(name, "download-report %Y-%m-%d %H-%M-%S.json") <= after


def test_three_sessions_keep_three_reports(
    new_engine: Callable[[], DownloadEngine], tmp_path: Path
) -> None:
    folder = tmp_path / "download-reports"
    saved: dict[Path, bytes] = {}
    for content in (VIDEO, AUDIO, SUBTITLES):
        prefs = Preferences(
            video_pause_seconds=0,
            playlist_subfolder=False,
            content=content,
            subtitle_languages=("es",),
        )
        report = new_engine().download(URL, tmp_path, False, prefs)
        path = Path(report["report_path"])
        assert read(path) == report
        assert report["content"] == content
        assert all(earlier.read_bytes() == data for earlier, data in saved.items())
        saved[path] = path.read_bytes()
    names = [f"{NAME}.json", f"{NAME} (2).json", f"{NAME} (3).json"]
    assert [path.name for path in saved] == names
    assert sorted(path.name for path in folder.iterdir()) == sorted(names)


def test_reports_of_earlier_versions_do_not_change(
    new_engine: Callable[[], DownloadEngine], tmp_path: Path
) -> None:
    session = tmp_path / ".ytsd-reports" / "20261228T080000-abcdef12.json"
    latest = tmp_path / "download-report.json"
    session.parent.mkdir()
    session.write_text("session", encoding="utf-8")
    latest.write_text("latest", encoding="utf-8")
    new_engine().download(URL, tmp_path, False, PREFERENCES)
    assert list(session.parent.iterdir()) == [session]
    assert session.read_text(encoding="utf-8") == "session"
    assert latest.read_text(encoding="utf-8") == "latest"


def test_report_on_disk_includes_each_finished_video(
    new_engine: Callable[[], DownloadEngine], tmp_path: Path
) -> None:
    instance = new_engine()
    on_disk = []

    def metadata(url: str, **kwargs: Any) -> dict[str, Any]:
        assert instance.report
        on_disk.append(copy.deepcopy(read(Path(instance.report["report_path"]))))
        raise RuntimeError("Unavailable")

    instance._metadata = metadata  # type: ignore[method-assign, assignment]
    report = instance.download([URL, OTHER_URL], tmp_path, False, PREFERENCES)
    assert [[item["url"] for item in saved["items"]] for saved in on_disk] == [[], [URL]]
    assert [saved["state"] for saved in on_disk] == ["running", "running"]
    assert read(Path(report["report_path"])) == report
    assert len(report["items"]) == 2


@pytest.mark.parametrize("cancelled", [True, False])
def test_cancelled_and_failed_sessions_keep_their_report(
    new_engine: Callable[[], DownloadEngine],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    cancelled: bool,
) -> None:
    instance = new_engine()
    if cancelled:
        instance.cancel()
    else:
        monkeypatch.setattr(instance, "missing_tools", lambda: ["fixture"])
    with pytest.raises(Cancelled if cancelled else RuntimeError):
        instance.download(URL, tmp_path, False, PREFERENCES)
    saved = read(tmp_path / "download-reports" / f"{NAME}.json")
    assert saved == instance.report
    assert saved["state"] == ("cancelled" if cancelled else "failed")


def test_a_folder_that_cannot_be_written_is_an_error(
    new_engine: Callable[[], DownloadEngine], tmp_path: Path
) -> None:
    (tmp_path / "download-reports").write_text("not a folder", encoding="utf-8")
    instance = new_engine()
    with pytest.raises(OSError):
        instance.download(URL, tmp_path, False, PREFERENCES)
    # There is no report, so the interface must not show the path of one.
    assert instance.report is None
