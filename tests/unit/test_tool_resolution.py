"""Active yt-dlp resolution, origin and shadowed copies, with synthetic PATH folders."""

import os
import threading
from collections.abc import Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Protocol
from unittest.mock import Mock

import pytest

from youtube_smart_downloader.app import App
from youtube_smart_downloader.engine import DownloadEngine
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tool_updates import PinState, UpdateState
from youtube_smart_downloader.tools import (
    SPECS,
    YT_DLP,
    Origin,
    ToolCopy,
    ToolManager,
    ToolPaths,
    ToolStatus,
    executable_origin,
    find_other_copies,
    resolve_in_path,
)
from youtube_smart_downloader.tools_view import (
    SHADOWED_NOTICE,
    ToolsContent,
    advanced_details,
    tool_notices,
)

# Only Windows has winget copies.
pytestmark = pytest.mark.usefixtures("windows")
CHECKED = UpdateState(pins=PinState())
FILE_NAME = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
WINGET_FOLDER = "Microsoft/WinGet/Packages/yt-dlp.yt-dlp_Source"


def add_copy(folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / FILE_NAME
    path.write_bytes(b"synthetic")
    path.chmod(0o755)
    return str(path)


class Folders(Protocol):
    """Create yt-dlp copies with these names and put them in PATH."""

    def __call__(self, *names: str) -> list[str]: ...


@pytest.fixture
def folders(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Folders:
    """Create yt-dlp copies and put their folders in PATH, in the given order."""
    # shutil.which can also look in the current folder on Windows.
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")

    def build(*names: str) -> list[str]:
        paths = [add_copy(tmp_path / name) for name in names]
        monkeypatch.setenv("PATH", os.pathsep.join(str(Path(path).parent) for path in paths))
        return paths

    return build


def same(first: str, second: str) -> bool:
    return os.path.normcase(first) == os.path.normcase(second)


def status(origin: Origin = "other", others: Iterable[ToolCopy] = (), **kwargs: Any) -> ToolStatus:
    folder = WINGET_FOLDER if origin == "winget" else "venv"
    return ToolStatus(
        YT_DLP,
        path=f"/synthetic/{folder}/{FILE_NAME}",
        version="2026.10.26",
        other_copies=tuple(others),
        **kwargs,
    )


WINGET_COPY = ToolCopy(f"/synthetic/{WINGET_FOLDER}/{FILE_NAME}", "winget", "2026.12.12")
FOREIGN_COPY = ToolCopy(f"/synthetic/pip/{FILE_NAME}", "other")


def test_first_copy_in_path_is_active_and_absolute(folders: Folders) -> None:
    first, _second = folders("venv", WINGET_FOLDER)
    assert same(resolve_in_path("yt-dlp"), first)
    assert os.path.isabs(resolve_in_path("yt-dlp"))


def test_missing_yt_dlp_resolves_to_nothing(
    monkeypatch: pytest.MonkeyPatch, folders: Folders, tmp_path: Path
) -> None:
    folders()
    monkeypatch.setenv("PATH", str(tmp_path / "absent"))
    assert resolve_in_path("yt-dlp") == ""


def test_relative_path_entry_is_made_absolute(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    add_copy(tmp_path / "tools")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "tools")
    assert os.path.isabs(resolve_in_path("yt-dlp"))


def test_origin_depends_on_the_exact_package_folder() -> None:
    package = YT_DLP.package
    assert executable_origin(f"/x/{WINGET_FOLDER}/yt-dlp.exe", package) == "winget"
    assert executable_origin("/x/WinGet/Packages/yt-dlp.FFmpeg_S/yt-dlp.exe", package) == "other"
    assert executable_origin("/x/venv/Scripts/yt-dlp.exe", package) == "other"


def test_foreign_copy_ahead_of_winget_is_reported_as_shadowing(folders: Folders) -> None:
    active, winget = folders("venv", WINGET_FOLDER)
    copies = find_other_copies(YT_DLP, active)
    assert [copy.origin for copy in copies] == ["winget"]
    assert same(copies[0].path, winget)
    assert ToolStatus(YT_DLP, path=active, other_copies=copies).shadows_winget


def test_winget_copy_first_is_not_shadowed(folders: Folders) -> None:
    active, _foreign = folders(WINGET_FOLDER, "pip")
    result = ToolStatus(YT_DLP, path=active, other_copies=find_other_copies(YT_DLP, active))
    assert result.origin == "winget" and len(result.other_copies) == 1
    assert not result.shadows_winget


def test_several_foreign_copies_without_winget_do_not_warn(folders: Folders) -> None:
    active, *_ = folders("venv", "pip")
    result = ToolStatus(YT_DLP, path=active, other_copies=find_other_copies(YT_DLP, active))
    assert len(result.other_copies) == 1 and not result.shadows_winget


def test_repeated_path_entries_count_once(folders: Folders) -> None:
    active, *_ = folders("venv", "venv", "pip", "pip")
    assert len(find_other_copies(YT_DLP, active)) == 1


def test_links_to_the_same_file_count_once_and_keep_the_winget_origin(
    folders: Folders, tmp_path: Path
) -> None:
    link, winget = folders("links", WINGET_FOLDER)
    Path(link).unlink()
    try:
        Path(link).symlink_to(winget)
    except OSError:
        pytest.skip("Creating symbolic links is not permitted here")
    assert find_other_copies(YT_DLP, link) == ()
    assert executable_origin(link, YT_DLP.package) == "winget"


def test_empty_path_entries_are_ignored(
    monkeypatch: pytest.MonkeyPatch, folders: Folders, tmp_path: Path
) -> None:
    active, _other = folders("venv", "pip")
    add_copy(tmp_path / "cwd")
    monkeypatch.setenv("PATH", os.environ["PATH"] + os.pathsep + os.pathsep)
    assert len(find_other_copies(YT_DLP, active)) == 1


def test_probe_runs_the_resolved_path_and_lists_other_copies(folders: Folders) -> None:
    active, winget = folders("venv", WINGET_FOLDER)
    manager = ToolManager(threading.Event())
    manager.runner.run = Mock(return_value="2026.10.26")  # type: ignore[method-assign]
    result = manager.probe()[0]
    assert same(manager.runner.run.call_args_list[0].args[0][0], active)
    assert result.usable and result.shadows_winget
    # Inactive copies are not executed while checking readiness.
    assert manager.runner.run.call_count == 1


def test_broken_active_copy_still_reports_the_others(folders: Folders) -> None:
    folders("venv", WINGET_FOLDER)
    manager = ToolManager(threading.Event())
    manager.runner.run = Mock(side_effect=RuntimeError("broken"))  # type: ignore[method-assign]
    result = manager.probe()[0]
    assert not result.usable and result.shadows_winget


def test_inspect_copies_adds_versions_and_tolerates_broken_copies() -> None:
    manager = ToolManager(threading.Event())

    def run(command: list[str], **kwargs: Any) -> str:
        if "pip" in command[0]:
            raise TimeoutError("silent")
        return "2026.12.12"

    manager.runner.run = Mock(side_effect=run)  # type: ignore[method-assign]
    unversioned = ToolCopy(WINGET_COPY.path, "winget")
    result = manager.inspect_copies([status(others=[unversioned, FOREIGN_COPY])])[0]
    assert [copy.version for copy in result.other_copies] == ["2026.12.12", ""]
    assert result.usable


def test_inspect_copies_can_be_cancelled() -> None:
    manager = ToolManager(threading.Event())
    manager.runner.run = Mock(side_effect=Cancelled)  # type: ignore[method-assign]
    with pytest.raises(Cancelled):
        manager.inspect_copies([status(others=[FOREIGN_COPY])])


def test_impersonation_query_uses_the_given_executable() -> None:
    manager = ToolManager(threading.Event())
    manager.runner.run = Mock(return_value="")  # type: ignore[method-assign]
    manager.impersonation_targets("/synthetic/yt-dlp")
    assert manager.runner.run.call_args.args[0][0] == "/synthetic/yt-dlp"


def test_engine_runs_the_given_executable_for_metadata_and_downloads() -> None:
    engine = DownloadEngine(Mock(), Mock(), tools=ToolPaths(yt_dlp="/synthetic/yt-dlp"))
    engine.runner.run = Mock(return_value="{}")  # type: ignore[method-assign]
    engine._metadata("https://youtu.be/abcdefghijk")
    engine._run(["--load-info-json", "media.json"])
    assert [call.args[0][0] for call in engine.runner.run.call_args_list] == [
        "/synthetic/yt-dlp"
    ] * 2


def test_engine_keeps_its_executable_when_path_changes(
    monkeypatch: pytest.MonkeyPatch, folders: Folders, tmp_path: Path
) -> None:
    active, *_ = folders("venv")
    engine = DownloadEngine(Mock(), Mock())
    monkeypatch.setenv("PATH", str(Path(add_copy(tmp_path / "later")).parent))
    assert same(engine.tools.yt_dlp, active)


def test_engine_reports_yt_dlp_missing_if_the_file_disappears(folders: Folders) -> None:
    active, *_ = folders("venv")
    engine = DownloadEngine(Mock(), Mock(), tools=ToolPaths(yt_dlp=active))
    assert "yt-dlp" not in engine.missing_tools()
    Path(active).unlink()
    assert "yt-dlp" in engine.missing_tools()


def test_default_notices_are_plain_and_have_no_technical_details() -> None:
    shadowed = status(others=[WINGET_COPY])
    assert tool_notices([shadowed], CHECKED) == [SHADOWED_NOTICE]
    text = " ".join(tool_notices([shadowed, ToolStatus(SPECS[3], path="/synthetic/deno")], CHECKED))
    assert "deno" in text and "Downloads are blocked" in text
    assert "/synthetic" not in text and "2026." not in text


def test_notices_without_problems_or_before_the_first_check() -> None:
    assert tool_notices([status(origin="winget")], CHECKED) == ["Nothing needs your attention."]
    assert "not been checked" in tool_notices([], UpdateState())[0]


def test_advanced_details_identify_every_copy() -> None:
    text = advanced_details([status(others=[WINGET_COPY, FOREIGN_COPY])], CHECKED)
    active, winget, foreign, pins = text.split("\n\n")
    assert "in use" in active and "2026.10.26" in active and "not installed by winget" in active
    assert "2026.12.12" in winget and "Origin: winget" in winget and WINGET_COPY.path in winget
    assert "Version: unknown" in foreign and FOREIGN_COPY.path in foreign
    assert pins.endswith("None")
    missing = ToolStatus(SPECS[0], error="Not found")
    assert advanced_details([missing], CHECKED).startswith("No yt-dlp in use.")


@pytest.mark.parametrize("shadowed", [True, False])
def test_main_window_warns_about_a_shadowed_winget_copy(shadowed: bool) -> None:
    app: Any = SimpleNamespace(
        worker=None,
        closing=False,
        install_button=Mock(),
        status_label=Mock(),
        _log=Mock(),
        _set_busy=Mock(),
        _set_tool_statuses=Mock(),
        _notice_shown=False,
        managed_tools_offered=True,
    )
    result = status(
        origin="other" if shadowed else "winget",
        others=[WINGET_COPY] if shadowed else [],
        update="unknown" if shadowed else "current",
    )
    App._tools_updates(app, [result], CHECKED)
    assert ("another copy" in app.status_label.configure.call_args.kwargs["text"]) is shadowed


def test_open_tools_window_is_refreshed_after_a_check() -> None:
    window = Mock()
    app: Any = SimpleNamespace(_tools_window=window, _busy=False, _tool_result="")
    app._tools_content = lambda: App._tools_content(app)
    app._refresh_tools_window = lambda: App._refresh_tools_window(app)
    App._set_tool_statuses(app, [status()], CHECKED)
    window.refresh.assert_called_once_with(ToolsContent(app.tool_statuses, CHECKED))
    window.winfo_exists.return_value = False
    App._set_tool_statuses(app, [], CHECKED)
    window.refresh.assert_called_once()
