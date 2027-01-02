"""Which copy of each tool the user chose, and the copies that the application manages."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

from . import platforms
from .storage import atomic_text

Channel = Literal["stable", "nightly"]
SourceKind = Literal["path", "winget", "managed"]

CHANNELS: tuple[Channel, ...] = ("stable", "nightly")
SCHEMA = 2
# Version 0.3 only managed yt-dlp, which is a single file.
SCHEMA_SINGLE_FILE = 1
# Names that this application creates in its folder; nothing else is ever deleted.
STAGING_PREFIX = "download-"
# Windows Explorer and Finder can create these anywhere, and no tool reads them.
IGNORED_FILES = frozenset({"desktop.ini", "thumbs.db", ".ds_store"})
_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+.-]*")


@dataclass(frozen=True)
class Download:
    """What a project publishes on GitHub for one system."""

    repository: str
    # Name of the program or archive, with {version} and {branch}, which is 9.1 for 9.1.2.
    file: str
    # Name of the file with the checksums, with {file}.
    checksums: str
    # What goes before the version in the tag. None if the tag names a daily build instead.
    tag_prefix: str | None = ""
    # The files to extract, by their full name in the archive. The group that matches is the name
    # of the stored file. None if the download is the program itself.
    content: re.Pattern[str] | None = None
    # Regular expression of what its programs report after the version.
    reported_suffix: str = ""
    # Whether only the releases that cannot be changed after they are published are valid.
    immutable: bool = False


@dataclass(frozen=True)
class Distribution:
    """Programs that are downloaded, checked and replaced as one unit."""

    # Also the name of its folder.
    name: str
    label: str
    # Strict, because the version becomes part of a folder name and of addresses.
    version: re.Pattern[str]
    # The first one is the main program.
    programs: tuple[str, ...]
    downloads: Mapping[platforms.System, Download] = field(compare=False, repr=False)

    @property
    def executables(self) -> tuple[str, ...]:
        """File names of its programs on the system in use."""
        suffix = ".exe" if platforms.on_windows() else ""
        return tuple(name + suffix for name in self.programs)

    @property
    def download(self) -> Download:
        """What is published for the system in use, without checking its processor."""
        return self.downloads[platforms.system()]


def _yt_dlp(file: str) -> Download:
    return Download("yt-dlp/yt-dlp", file, "SHA2-256SUMS")


def _deno(target: str, program: str) -> Download:
    return Download(
        "denoland/deno",
        f"deno-{target}.zip",
        "{file}.sha256sum",
        tag_prefix="v",
        content=re.compile(f"({re.escape(program)})"),
    )


def _ffmpeg_build(file: str, programs: str) -> Download:
    """Describe a daily build, whose programs also report its date."""
    return Download(
        "FFmpeg-Builds/FFmpeg-Builds",
        file,
        "checksums.sha256",
        tag_prefix=None,
        content=re.compile(rf"[^/]+/(?:bin/({programs})|(LICENSE\.txt))"),
        reported_suffix="(?:-[0-9]{8})?",
    )


YT_DLP_DISTRIBUTION = Distribution(
    "yt-dlp",
    "yt-dlp",
    re.compile(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?"),
    ("yt-dlp",),
    {
        "windows": _yt_dlp("yt-dlp.exe"),
        "linux": _yt_dlp("yt-dlp_linux"),
        "macos": _yt_dlp("yt-dlp_macos"),
    },
)
DENO_DISTRIBUTION = Distribution(
    "deno",
    "Deno",
    re.compile(r"[0-9]+\.[0-9]+\.[0-9]+"),
    ("deno",),
    {
        "windows": _deno("x86_64-pc-windows-msvc", "deno.exe"),
        "linux": _deno("x86_64-unknown-linux-gnu", "deno"),
        "macos": _deno("aarch64-apple-darwin", "deno"),
    },
)
# Stable builds only: the version, then the commits added to its branch, such as
# n9.1-7-gb19b76de55, or 9.1 on macOS. Development builds start with "N". ffplay is never
# extracted, because the application does not use it.
FFMPEG_DISTRIBUTION = Distribution(
    "ffmpeg",
    "FFmpeg",
    re.compile(r"n?[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:-[0-9]+-g[0-9a-f]+)?"),
    ("ffmpeg", "ffprobe"),
    {
        "windows": _ffmpeg_build(
            "ffmpeg-{version}-win64-gpl-shared-{branch}.zip",
            r"ffmpeg\.exe|ffprobe\.exe|[a-z]+-[0-9]+\.dll",
        ),
        # Without separate libraries, which would be links in another folder.
        "linux": _ffmpeg_build("ffmpeg-{version}-linux64-gpl-{branch}.tar.xz", "ffmpeg|ffprobe"),
        "macos": Download(
            "jauderho/ffmpeg4apple",
            "ffmpeg-{version}-macos-arm64.tar.gz",
            "SHA256SUMS.txt",
            content=re.compile(r"(?:\./)?(ffmpeg|ffprobe)-[0-9.]+-macos-arm64"),
            reported_suffix="-jauderho/ffmpeg4apple",
            immutable=True,
        ),
    },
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
    return platforms.user_folder("data") / "tools"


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
