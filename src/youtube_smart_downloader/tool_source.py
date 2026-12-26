"""Which copy of each tool the user chose, and the copies that the application manages."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, cast

from .storage import atomic_text

Channel = Literal["stable", "nightly"]
SourceKind = Literal["path", "winget", "managed"]

CHANNELS: tuple[Channel, ...] = ("stable", "nightly")
SCHEMA = 2
# Version 0.3 only managed yt-dlp, which is a single file.
SCHEMA_SINGLE_FILE = 1
# Names that this application creates in its folder; nothing else is ever deleted.
STAGING_PREFIX = "download-"
# Windows Explorer can create these anywhere, and no tool reads them.
IGNORED_FILES = frozenset({"desktop.ini", "thumbs.db"})
_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+.-]*")


@dataclass(frozen=True)
class Distribution:
    """Programs that are downloaded, checked and replaced as one unit."""

    # Also the name of its folder.
    name: str
    label: str
    # Strict, because the version becomes part of a folder name and of addresses.
    version: re.Pattern[str]
    # File names of its programs on Windows; the first one is the main program.
    executables: tuple[str, ...]


YT_DLP_DISTRIBUTION = Distribution(
    "yt-dlp",
    "yt-dlp",
    re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?"),
    ("yt-dlp.exe",),
)
DENO_DISTRIBUTION = Distribution(
    "deno", "Deno", re.compile(r"[0-9]+\.[0-9]+\.[0-9]+"), ("deno.exe",)
)
# Stable builds only: the version, then the commits added to its branch, such as
# n9.1-7-gb19b76de55. Development builds start with "N".
FFMPEG_DISTRIBUTION = Distribution(
    "ffmpeg",
    "FFmpeg",
    re.compile(r"n[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-[0-9]+-g[0-9a-f]+)?"),
    ("ffmpeg.exe", "ffprobe.exe"),
)


@dataclass(frozen=True)
class Source:
    """Where the active copy of a tool comes from; "path" is the default, the first in PATH."""

    kind: SourceKind = "path"
    channel: Channel | None = None
    version: str = ""


@dataclass(frozen=True)
class ManagedCopy:
    """A verified copy downloaded by the application."""

    channel: Channel
    version: str
    # Name and SHA-256 of every file in its folder.
    files: tuple[tuple[str, str], ...]

    @property
    def source(self) -> Source:
        """Source that selects this managed copy."""
        return Source("managed", self.channel, self.version)


@dataclass(frozen=True)
class SourceState:
    """The chosen source, the one to go back to and the managed copies of both."""

    chosen: Source = Source()
    previous: Source | None = None
    copies: tuple[ManagedCopy, ...] = ()


# Falling back to PATH would change the tool in use without telling the user, so an
# unreadable record counts as a damaged managed copy with the PATH one as alternative.
UNREADABLE = SourceState(Source("managed"), Source())


def managed_folder() -> Path:
    """Return the local, non-roaming folder of the managed tools."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "YouTubeSmartDownloader" / "tools"


def file_sha256(path: Path) -> str:
    """Return the SHA-256 of a file in lowercase hexadecimal."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _parse_source(data: dict[str, Any], copies: tuple[ManagedCopy, ...]) -> Source:
    if data["kind"] in ("path", "winget"):
        return Source(cast(SourceKind, data["kind"]))
    for copy in copies:
        if data["kind"] == "managed" and asdict(copy.source) == data:
            return copy.source
    raise ValueError("Unknown source")


class SourceStore:
    """The state file and the folders of the managed copies of one distribution."""

    def __init__(self, distribution: Distribution, tools_folder: Path | None = None) -> None:
        self.distribution = distribution
        self.folder = (tools_folder or managed_folder()) / distribution.name
        self.state_path = self.folder / "state.json"
        self._copy_folder = re.compile(
            rf"(?:{'|'.join(CHANNELS)})-(?:{distribution.version.pattern})"
        )

    def load(self) -> SourceState:
        """Read the state; without a file, nothing has been chosen yet."""
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            copies = tuple(self._parse_copy(item, data["schema"]) for item in data["copies"])
            previous = data["previous"]
            return SourceState(
                _parse_source(data["chosen"], copies),
                None if previous is None else _parse_source(previous, copies),
                copies,
            )
        except FileNotFoundError:
            return SourceState()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return UNREADABLE

    def _parse_copy(self, data: dict[str, Any], schema: object) -> ManagedCopy:
        channel, version = data["channel"], data["version"]
        if schema == SCHEMA_SINGLE_FILE:
            files = {self.distribution.executables[0]: data["sha256"]}
        elif schema == SCHEMA:
            files = data["files"]
        else:
            raise ValueError("Unknown schema")
        # Paths are built from these values, so they must not contain anything else.
        if (
            channel not in CHANNELS
            or not self.distribution.version.fullmatch(version)
            or not set(self.distribution.executables) <= files.keys()
            or not all(
                _FILE_NAME.fullmatch(name) and re.fullmatch(r"[0-9a-f]{64}", sha256)
                for name, sha256 in files.items()
            )
        ):
            raise ValueError("Invalid managed copy")
        return ManagedCopy(cast(Channel, channel), version, tuple(files.items()))

    def copy_folder(self, source: Source) -> Path:
        """Return the folder of a managed source."""
        return self.folder / f"{source.channel}-{source.version}"

    def path(self, source: Source, executable: str = "") -> Path:
        """Return where a program of a managed source is stored, by default the main one."""
        return self.copy_folder(source) / (executable or self.distribution.executables[0])

    def problem(self, state: SourceState, source: Source) -> str:
        """Explain why a managed copy must not be executed, or return an empty string."""
        label = self.distribution.label
        copy = next((c for c in state.copies if c.source == source), None)
        if copy is None:
            return f"The app cannot read its record of which {label} to use"
        folder = self.copy_folder(source)
        try:
            # A library or a plugin added next to a program would be loaded by it.
            present = {p.name for p in folder.iterdir() if p.name.lower() not in IGNORED_FILES}
            intact = present <= {name for name, _ in copy.files} and all(
                file_sha256(folder / name) == sha256 for name, sha256 in copy.files
            )
        except FileNotFoundError:
            return f"The {label} downloaded by this app is missing"
        except OSError as exc:
            return f"The {label} downloaded by this app cannot be read ({type(exc).__name__})"
        return (
            "" if intact else f"The {label} downloaded by this app was changed after installation"
        )

    def activate(
        self, source: Source, *, copy: ManagedCopy | None = None, keep_current: bool = True
    ) -> None:
        """Choose a source that has already been checked.

        Args:
            source: The new active source.
            copy: The record of a newly installed managed copy.
            keep_current: Whether the replaced source becomes the previous one. A damaged
                copy must not, because going back to it would only fail.
        """
        state = self.load()
        previous = state.previous
        if keep_current and state.chosen != source:
            previous = state.chosen
        if previous == source:
            previous = None
        known = [c for c in state.copies if copy is None or c.source != copy.source]
        if copy is not None:
            known.append(copy)
        copies = [c for c in known if c.source in (source, previous)]
        data = {
            "schema": SCHEMA,
            "chosen": asdict(source),
            "previous": None if previous is None else asdict(previous),
            "copies": [
                {"channel": c.channel, "version": c.version, "files": dict(c.files)} for c in copies
            ],
        }
        atomic_text(self.state_path, json.dumps(data, indent=2))
        self._delete_unused({self.copy_folder(c.source).name for c in copies})

    def _delete_unused(self, keep: set[str]) -> None:
        """Delete older copies and interrupted downloads; what is in use stays until later."""
        for item in self.folder.iterdir():
            if self._copy_folder.fullmatch(item.name) and item.name not in keep:
                shutil.rmtree(item, ignore_errors=True)
            elif item.name.startswith(STAGING_PREFIX):
                try:
                    item.unlink()
                except OSError:
                    pass  # Another instance may still be downloading it.
