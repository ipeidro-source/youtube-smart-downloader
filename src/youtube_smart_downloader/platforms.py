"""Operating system in use and the folders that it reserves for each user.

Every module asks here, so that a difference between systems is a short condition.
"""

from __future__ import annotations

import ctypes
import os
import platform
import re
import sys
from pathlib import Path
from typing import Literal

System = Literal["windows", "linux", "macos"]
FolderKind = Literal["config", "cache", "data"]

APPLICATION_FOLDER = "YouTubeSmartDownloader"

# Environment variable with each folder, and the folder inside the one of the user without it.
_FOLDERS: dict[System, dict[FolderKind, tuple[str, str]]] = {
    "windows": {
        "config": ("APPDATA", ".config"),
        "cache": ("APPDATA", ".config"),
        "data": ("LOCALAPPDATA", ".local/share"),
    },
    "linux": {
        "config": ("XDG_CONFIG_HOME", ".config"),
        "cache": ("XDG_CACHE_HOME", ".cache"),
        "data": ("XDG_DATA_HOME", ".local/share"),
    },
    "macos": {
        "config": ("", "Library/Application Support"),
        "cache": ("", "Library/Caches"),
        "data": ("", "Library/Application Support"),
    },
}

# Processors with external tools to download. Windows is not here because it is not checked: the
# ones with ARM also run programs for x64.
_TOOL_PROCESSORS: dict[System, str] = {"linux": "x86_64", "macos": "arm64"}
# FFmpeg for macOS verifies the servers, but does not find the certificates of the system.
_MACOS_CERTIFICATES = "/etc/ssl/cert.pem"

# xdg-user-dirs writes this file for a shell: a folder of the user, or an absolute one.
_DOWNLOADS = re.compile(
    r'^[ \t]*XDG_DOWNLOAD_DIR=(?:"(\$HOME)?(/(?:[^"\\$`\n]|\\.)*)")[ \t]*$', re.MULTILINE
)


def system() -> System:
    """Return the system in use. Any other Unix is treated as Linux."""
    if sys.platform == "win32":
        return "windows"
    return "macos" if sys.platform == "darwin" else "linux"


def on_windows() -> bool:
    """Tell whether the system in use is Windows."""
    return system() == "windows"


def can_download_tools() -> bool:
    """Tell whether the external tools are published for the system and processor in use."""
    return on_windows() or platform.machine() == _TOOL_PROCESSORS[system()]


def tool_environment() -> dict[str, str] | None:
    """Return the environment of the external tools, or None to use the one of the application."""
    if system() != "macos":
        return None
    return {"SSL_CERT_FILE": _MACOS_CERTIFICATES, **os.environ}


def release_library_path() -> None:
    """Let the programs that a package starts use the libraries of the user, not its own ones.

    PyInstaller changes where the process looks for libraries, and its children inherit it. The
    libraries of the application itself are already located.
    """
    if not getattr(sys, "frozen", False):
        return
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    if system() == "linux":
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            os.environ["LD_LIBRARY_PATH"] = original


def create_folder(folder: Path) -> None:
    """Create a folder and its missing parents, which only the current user can change."""
    if not folder.parent.exists():
        create_folder(folder.parent)
    folder.mkdir(mode=0o755, exist_ok=True)


def _base_folder(kind: FolderKind) -> Path:
    variable, default = _FOLDERS[system()][kind]
    value = os.environ.get(variable) if variable else None
    # The XDG specification says that a relative path must be ignored.
    if value and (on_windows() or os.path.isabs(value)):
        return Path(value)
    return Path.home() / default


def user_folder(kind: FolderKind) -> Path:
    """Return the folder of the application for its preferences, caches or other data."""
    return _base_folder(kind) / APPLICATION_FOLDER


def earlier_config_folder() -> Path | None:
    """Return where version 0.5.0 left the preferences, if the system now uses another folder."""
    folder = Path.home() / ".config" / APPLICATION_FOLDER
    return None if on_windows() or folder == user_folder("config") else folder


def downloads_folder() -> Path:
    """Return the downloads folder of the user, which can have another name on Linux."""
    default = Path.home() / "Downloads"
    if system() != "linux":
        return default
    try:
        text = (_base_folder("config") / "user-dirs.dirs").read_text(encoding="utf-8")
    except (OSError, ValueError):
        return default
    found = _DOWNLOADS.findall(text)
    if not found:
        return default
    in_home, value = found[-1]
    path = re.sub(r"\\(.)", r"\1", value)
    folder = Path(f"{Path.home()}{path}" if in_home else path)
    # The folder of the user itself means that there is none for downloads.
    return default if folder == Path.home() else folder
