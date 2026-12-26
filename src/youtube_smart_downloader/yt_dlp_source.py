"""Which yt-dlp the user chose, and the copies of it that the application manages."""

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
EXECUTABLE = "yt-dlp.exe"
VERSION = re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?")
SCHEMA = 1
# Names that this application creates in its folder; nothing else is ever deleted.
STAGING_PREFIX = "download-"
_COPY_FOLDER = re.compile(rf"(?:{'|'.join(CHANNELS)})-{VERSION.pattern}")


@dataclass(frozen=True)
class Source:
    """Where the active yt-dlp comes from; "path" is the default, the first one in PATH."""

    kind: SourceKind = "path"
    channel: Channel | None = None
    version: str = ""


@dataclass(frozen=True)
class ManagedCopy:
    """A verified copy downloaded by the application."""

    channel: Channel
    version: str
    sha256: str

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


# Falling back to PATH would change the yt-dlp in use without telling the user, so an
# unreadable record counts as a damaged managed copy with the PATH one as alternative.
UNREADABLE = SourceState(Source("managed"), Source())


def managed_folder() -> Path:
    """Return the local, non-roaming folder of the managed copies."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share")
    return base / "YouTubeSmartDownloader" / "tools" / "yt-dlp"


def file_sha256(path: Path) -> str:
    """Return the SHA-256 of a file in lowercase hexadecimal."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _parse_copy(data: dict[str, Any]) -> ManagedCopy:
    channel, version, sha256 = data["channel"], data["version"], data["sha256"]
    # The folder name is built from these values, so they must not contain anything else.
    if (
        channel not in CHANNELS
        or not VERSION.fullmatch(version)
        or not re.fullmatch(r"[0-9a-f]{64}", sha256)
    ):
        raise ValueError("Invalid managed copy")
    return ManagedCopy(cast(Channel, channel), version, sha256)


def _parse_source(data: dict[str, Any], copies: tuple[ManagedCopy, ...]) -> Source:
    if data["kind"] in ("path", "winget"):
        return Source(cast(SourceKind, data["kind"]))
    for copy in copies:
        if data["kind"] == "managed" and asdict(copy.source) == data:
            return copy.source
    raise ValueError("Unknown source")


class SourceStore:
    """The state file and the folders of the managed copies."""

    def __init__(self, folder: Path | None = None) -> None:
        self.folder = folder or managed_folder()
        self.state_path = self.folder / "state.json"

    def load(self) -> SourceState:
        """Read the state; without a file, nothing has been chosen yet."""
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if data["schema"] != SCHEMA:
                raise ValueError("Unknown schema")
            copies = tuple(_parse_copy(item) for item in data["copies"])
            previous = data["previous"]
            return SourceState(
                _parse_source(data["chosen"], copies),
                None if previous is None else _parse_source(previous, copies),
                copies,
            )
        except FileNotFoundError:
            return SourceState()
        except (OSError, ValueError, KeyError, TypeError):
            return UNREADABLE

    def path(self, source: Source) -> Path:
        """Return where the executable of a managed source is stored."""
        return self.folder / f"{source.channel}-{source.version}" / EXECUTABLE

    def problem(self, state: SourceState, source: Source) -> str:
        """Explain why a managed copy must not be executed, or return an empty string."""
        copy = next((c for c in state.copies if c.source == source), None)
        if copy is None:
            return "The app cannot read its record of which yt-dlp to use"
        try:
            intact = file_sha256(self.path(source)) == copy.sha256
        except FileNotFoundError:
            return "The yt-dlp downloaded by this app is missing"
        except OSError as exc:
            return f"The yt-dlp downloaded by this app cannot be read ({type(exc).__name__})"
        return "" if intact else "The yt-dlp downloaded by this app was changed after installation"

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
            "copies": [asdict(c) for c in copies],
        }
        atomic_text(self.state_path, json.dumps(data, indent=2))
        self._delete_unused({self.path(c.source).parent.name for c in copies})

    def _delete_unused(self, keep: set[str]) -> None:
        """Delete older copies and interrupted downloads; what is in use stays until later."""
        for item in self.folder.iterdir():
            if _COPY_FOLDER.fullmatch(item.name) and item.name not in keep:
                shutil.rmtree(item, ignore_errors=True)
            elif item.name.startswith(STAGING_PREFIX):
                try:
                    item.unlink()
                except OSError:
                    pass  # Another instance may still be downloading it.
