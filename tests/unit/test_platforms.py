"""Folders of each system. They do not depend on the system that runs the tests."""

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from youtube_smart_downloader import platforms, settings
from youtube_smart_downloader.app_update import Instances
from youtube_smart_downloader.platforms import System
from youtube_smart_downloader.tool_releases import ReleaseCatalog
from youtube_smart_downloader.tool_source import managed_folder
from youtube_smart_downloader.tool_updates import UpdateErrors

NAME = "YouTubeSmartDownloader"


class Computer:
    """A user folder with the variables of the system under test."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
        self.home = home
        self._patch = monkeypatch
        monkeypatch.setattr(Path, "home", lambda: home)
        for name in ("APPDATA", "LOCALAPPDATA"):
            monkeypatch.delenv(name, raising=False)

    def use(self, system: System, **variables: Any) -> None:
        self._patch.setattr(platforms, "system", lambda: system)
        for name, value in variables.items():
            self._patch.setenv(name, str(value))

    def set_downloads(self, text: str, folder: str = ".config") -> None:
        path = self.home / folder / "user-dirs.dirs"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


@pytest.fixture
def computer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Computer:
    return Computer(monkeypatch, tmp_path)


def files() -> list[Path]:
    """Every file or folder that the application keeps for the user, by default."""
    client: Any = None
    return [
        settings.config_file(),
        UpdateErrors().errors_path,
        ReleaseCatalog(client).cache_path,
        managed_folder(),
        Instances().path,
    ]


@pytest.mark.parametrize("platform,expected", [("win32", "windows"), ("darwin", "macos")])
def test_system_in_use(monkeypatch: pytest.MonkeyPatch, platform: str, expected: str) -> None:
    monkeypatch.setattr("youtube_smart_downloader.platforms.sys.platform", platform)
    assert platforms.system() == expected


def test_windows_folders_are_the_ones_of_version_0_5_0(computer: Computer) -> None:
    roaming, local = computer.home / "roaming", computer.home / "local"
    computer.use("windows", APPDATA=roaming, LOCALAPPDATA=local, XDG_CONFIG_HOME="/other")
    assert files() == [
        roaming / NAME / "settings.json",
        roaming / NAME / "tool-update-errors.json",
        roaming / NAME / "tool-releases.json",
        local / NAME / "tools",
        local / NAME / "instances.lock",
    ]
    assert settings.load()["destination"] == str(computer.home / "Downloads")


@pytest.mark.parametrize("value", [None, "", "relative/folder"])
def test_linux_folders_without_valid_variables(computer: Computer, value: str | None) -> None:
    names = ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA")
    computer.use("linux", **({} if value is None else dict.fromkeys(names, value)))
    assert files() == [
        computer.home / ".config" / NAME / "settings.json",
        computer.home / ".config" / NAME / "tool-update-errors.json",
        computer.home / ".cache" / NAME / "tool-releases.json",
        computer.home / ".local/share" / NAME / "tools",
        computer.home / ".local/share" / NAME / "instances.lock",
    ]


def test_linux_folders_of_the_xdg_variables(computer: Computer, tmp_path: Path) -> None:
    config, cache, data = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    computer.use("linux", XDG_CONFIG_HOME=config, XDG_CACHE_HOME=cache, XDG_DATA_HOME=data)
    assert files() == [
        config / NAME / "settings.json",
        config / NAME / "tool-update-errors.json",
        cache / NAME / "tool-releases.json",
        data / NAME / "tools",
        data / NAME / "instances.lock",
    ]


def test_macos_folders(computer: Computer) -> None:
    computer.use("macos", XDG_CONFIG_HOME="/other", APPDATA="/other")
    support = computer.home / "Library/Application Support" / NAME
    assert files() == [
        support / "settings.json",
        support / "tool-update-errors.json",
        computer.home / "Library/Caches" / NAME / "tool-releases.json",
        support / "tools",
        support / "instances.lock",
    ]


# Downloads folder


@pytest.mark.parametrize(
    "text,expected",
    [
        ('XDG_DOWNLOAD_DIR="$HOME/Descargas"', "Descargas"),
        (
            '# A comment\nXDG_DESKTOP_DIR="$HOME/E"\nXDG_DOWNLOAD_DIR="$HOME/Más/Vídeos"\n',
            "Más/Vídeos",
        ),
        ('XDG_DOWNLOAD_DIR="$HOME/A"\nXDG_DOWNLOAD_DIR="$HOME/B"', "B"),
        ('XDG_DOWNLOAD_DIR="$HOME/My \\"files\\" \\$1"', 'My "files" $1'),
        ('XDG_DOWNLOAD_DIR="/media/disk/downloads"', "/media/disk/downloads"),
        # None, or not valid.
        ("", "Downloads"),
        ('XDG_DOWNLOAD_DIR="$HOME"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="$HOME/"', "Downloads"),
        ('#XDG_DOWNLOAD_DIR="$HOME/Descargas"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="Descargas"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="$HOMEWORK/Descargas"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="$OTHER/Descargas"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="$HOME/$(touch executed)"', "Downloads"),
        ('XDG_DOWNLOAD_DIR="$HOME/`touch executed`"', "Downloads"),
    ],
)
def test_downloads_folder_of_the_linux_desktop(
    computer: Computer, text: str, expected: str
) -> None:
    computer.use("linux")
    computer.set_downloads(text)
    folder = Path(expected) if expected.startswith("/") else computer.home / expected
    assert settings.load()["destination"] == str(folder)
    assert not (computer.home / "executed").exists()


def test_downloads_folder_is_read_from_the_configuration_folder(computer: Computer) -> None:
    computer.use("linux", XDG_CONFIG_HOME=computer.home / "configuration")
    computer.set_downloads('XDG_DOWNLOAD_DIR="$HOME/Ignored"')
    assert platforms.downloads_folder() == computer.home / "Downloads"
    computer.set_downloads('XDG_DOWNLOAD_DIR="$HOME/Descargas"', "configuration")
    assert platforms.downloads_folder() == computer.home / "Descargas"


def test_unreadable_downloads_configuration_is_ignored(computer: Computer) -> None:
    computer.use("linux")
    computer.set_downloads("")
    (computer.home / ".config/user-dirs.dirs").write_bytes(b'XDG_DOWNLOAD_DIR="$HOME/\xff"')
    assert platforms.downloads_folder() == computer.home / "Downloads"


@pytest.mark.parametrize("system", ["windows", "macos"])
def test_only_linux_has_a_configured_downloads_folder(computer: Computer, system: System) -> None:
    computer.use(system)
    computer.set_downloads('XDG_DOWNLOAD_DIR="$HOME/Descargas"')
    assert platforms.downloads_folder() == computer.home / "Downloads"


def test_saved_destination_is_kept(computer: Computer) -> None:
    computer.use("linux")
    computer.set_downloads('XDG_DOWNLOAD_DIR="$HOME/Descargas"')
    settings.save({"destination": "/media/videos"})
    assert settings.load()["destination"] == "/media/videos"


# Preferences of version 0.5.0


def leave_earlier_preferences(computer: Computer, text: str) -> Path:
    path = computer.home / ".config" / NAME / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


def use_another_folder(computer: Computer, system: System) -> None:
    computer.use(system, XDG_CONFIG_HOME=computer.home / "configuration")
    computer.use(system, APPDATA=computer.home / "roaming")


@pytest.mark.parametrize("system", ["linux", "macos"])
def test_earlier_preferences_are_copied_once(computer: Computer, system: System) -> None:
    use_another_folder(computer, system)
    text = '{"quality": "720", "destination": "/media/videos"}'
    earlier = leave_earlier_preferences(computer, text)
    data = settings.load()
    assert data["quality"] == "720" and data["destination"] == "/media/videos"
    saved = json.loads(settings.config_file().read_text(encoding="utf-8"))
    assert saved["quality"] == "720" and earlier.read_text(encoding="utf-8") == text
    settings.save({**data, "quality": "1080"})
    assert settings.load()["quality"] == "1080"


def test_earlier_preferences_are_used_if_they_cannot_be_copied(
    computer: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(data: dict[str, Any]) -> None:
        raise PermissionError("read only")

    use_another_folder(computer, "linux")
    leave_earlier_preferences(computer, '{"quality": "720"}')
    monkeypatch.setattr(settings, "save", fail)
    assert settings.load()["quality"] == "720"


def test_damaged_earlier_preferences_are_not_copied(computer: Computer) -> None:
    use_another_folder(computer, "linux")
    leave_earlier_preferences(computer, "damaged")
    assert settings.load()["quality"] == "best"
    assert not settings.config_file().exists()


def test_damaged_preferences_are_not_replaced_by_earlier_ones(computer: Computer) -> None:
    use_another_folder(computer, "linux")
    leave_earlier_preferences(computer, '{"quality": "720"}')
    settings.save({})
    settings.config_file().write_text("damaged", encoding="utf-8")
    assert settings.load()["quality"] == "best"


def test_windows_does_not_read_preferences_from_another_folder(computer: Computer) -> None:
    use_another_folder(computer, "windows")
    leave_earlier_preferences(computer, '{"quality": "720"}')
    assert settings.load()["quality"] == "best"


@pytest.mark.parametrize("original", [None, "", "/user/libraries"])
def test_programs_do_not_get_the_libraries_of_the_package(
    monkeypatch: pytest.MonkeyPatch, original: str | None
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/package:/user/libraries")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "")
    if original is None:
        monkeypatch.delenv("LD_LIBRARY_PATH_ORIG")
    else:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", original)
    platforms.release_library_path()
    assert os.environ.get("LD_LIBRARY_PATH") == original
    assert "LD_LIBRARY_PATH_ORIG" not in os.environ


def test_source_code_keeps_the_library_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "linux")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/user/libraries")
    platforms.release_library_path()
    assert os.environ["LD_LIBRARY_PATH"] == "/user/libraries"
