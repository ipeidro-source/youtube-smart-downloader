"""Verified copies of the external tools, installed on request, and changes of source."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .tool_releases import DOWNLOAD_LIMIT_BYTES, ManagedError, Release, ReleaseClient
from .tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    STAGING_PREFIX,
    YT_DLP_DISTRIBUTION,
    Distribution,
    ManagedCopy,
    Source,
    file_sha256,
)
from .tool_updates import UpdateErrors, short_error
from .tools import Recovery, ToolManager, ToolSpec, ToolStatus, windows_supported

# Far above the current size of the largest one, which is 200 MB for FFmpeg.
UNPACKED_LIMIT_BYTES = 800 * 1024 * 1024
# The first run of a new executable can wait for the antivirus.
FIRST_RUN_TIMEOUT_SECONDS = 60.0

# Files that are extracted, by their full name in the archive. ffplay is left out, because the
# application does not use it.
ARCHIVE_FILES = {
    DENO_DISTRIBUTION: re.compile(r"deno\.exe"),
    FFMPEG_DISTRIBUTION: re.compile(
        r"[^/]+/(?:bin/(?:ffmpeg\.exe|ffprobe\.exe|[a-z]+-[0-9]+\.dll)|LICENSE\.txt)"
    ),
}


def extract(archive: Path, distribution: Distribution, folder: Path) -> None:
    """Unpack the needed files of a verified archive, without its folders.

    Nothing is written with a name taken from the archive unless it matches the expected ones.
    """
    label = distribution.label
    try:
        with zipfile.ZipFile(archive) as content:
            wanted: dict[str, zipfile.ZipInfo] = {}
            for entry in content.infolist():
                path = PureWindowsPath(entry.filename)
                if path.anchor or ".." in path.parts:
                    raise ManagedError(f"The {label} archive contains an unsafe path")
                if ARCHIVE_FILES[distribution].fullmatch(entry.filename) is None:
                    continue
                if path.name in wanted:
                    raise ManagedError(f"The {label} archive contains a repeated file")
                wanted[path.name] = entry
            if not set(distribution.executables) <= wanted.keys():
                raise ManagedError(f"The {label} archive does not contain the expected files")
            # zipfile never writes more than the size declared for each entry.
            if sum(entry.file_size for entry in wanted.values()) > UNPACKED_LIMIT_BYTES:
                raise ManagedError(f"The {label} archive is larger than expected")
            for name, entry in wanted.items():
                with content.open(entry) as source, (folder / name).open("xb") as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as exc:
        if isinstance(exc, ManagedError):
            raise
        raise ManagedError(f"The {label} archive cannot be read") from exc


class ManagedTool:
    """Change the source of a tool; every operation checks the new one before using it."""

    def __init__(
        self,
        manager: ToolManager,
        client: ReleaseClient | None = None,
        distribution: Distribution = YT_DLP_DISTRIBUTION,
    ) -> None:
        self.manager = manager
        self.distribution = distribution
        self.store = manager.store(distribution)
        self.client = client or ReleaseClient(manager.runner.check_cancelled)

    def install(self, release: Release, log: Callable[[str], None]) -> ToolStatus:
        """Download, verify and activate a confirmed release.

        A copy that is already stored and intact is used without downloading it again.
        """
        label = self.distribution.label
        if release.distribution is not self.distribution:
            raise ValueError("The release belongs to another tool")
        if not self.distribution.version.fullmatch(release.version):
            raise ManagedError(f"That {label} version is not recognized")
        if not windows_supported():
            raise ManagedError(f"The app cannot download {label} on this system")
        source = Source("managed", release.channel, release.version)
        stored = self._check(source)
        if all(status.usable for status in stored):
            return self._activate(stored[0])
        try:
            copy = self._download(release, log)
        except OSError as exc:
            raise ManagedError(f"Could not save {label} ({exc.strerror})") from exc
        spec = stored[0].spec
        path = str(self.store.path(source))
        status = ToolStatus(spec, path=path, version=copy.version, source=source)
        return self._activate(status, copy)

    def _download(self, release: Release, log: Callable[[str], None]) -> ManagedCopy:
        """Store a release that matches its checksum and whose programs report its version."""
        expected = self.client.expected_sha256(release)
        self.store.folder.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=STAGING_PREFIX, dir=self.store.folder)
        staged = Path(name)
        reported = 0

        def progress(percentage: int) -> None:
            nonlocal reported
            if percentage >= reported + 25:
                reported = percentage - percentage % 25
                log(f"Downloading {release.title}: {reported}%")

        try:
            log(f"Downloading {release.title}...")
            digest = hashlib.sha256()
            with os.fdopen(descriptor, "wb") as stream:
                for chunk in self.client.read(
                    release, release.file, DOWNLOAD_LIMIT_BYTES, progress
                ):
                    digest.update(chunk)
                    stream.write(chunk)
            log("Checking the downloaded file...")
            if digest.hexdigest() != expected:
                raise ManagedError(
                    f"The downloaded {self.distribution.label} does not match its published "
                    "checksum"
                )
            return self._store(release, staged)
        finally:
            try:
                staged.unlink(missing_ok=True)
            except OSError:
                pass  # It is never used, and the next activation deletes it.

    def _store(self, release: Release, staged: Path) -> ManagedCopy:
        """Put the files of a verified download in their folder and run them once.

        The folder is not used until the state names it, so a failure leaves the active copy
        as it was. A damaged copy of the same release is replaced.
        """
        folder = self.store.copy_folder(Source("managed", release.channel, release.version))
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        try:
            if self.distribution in ARCHIVE_FILES:
                extract(staged, self.distribution, folder)
            else:
                staged.replace(folder / self.distribution.executables[0])
            files = tuple((p.name, file_sha256(p)) for p in sorted(folder.iterdir()))
            for spec, executable in self.manager.programs(self.distribution):
                self._check_first_run(release, spec, str(folder / executable))
            return ManagedCopy(release.channel, release.version, files)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def _check_first_run(self, release: Release, spec: ToolSpec, path: str) -> None:
        try:
            version = self.manager.version(spec, path, FIRST_RUN_TIMEOUT_SECONDS)
        except (OSError, RuntimeError, ValueError, TimeoutError) as exc:
            raise ManagedError(
                f"The downloaded {spec.name} does not work on this computer"
            ) from exc
        if not release.reported_by(version):
            raise ManagedError(f"The downloaded {spec.name} reports a different version")

    def go_back(self) -> ToolStatus:
        """Activate the previous source; the replaced one can be restored the same way."""
        previous = self.store.load().previous
        if previous is None:
            raise ManagedError("There is no previous source to go back to")
        return self.use(previous)

    def _check(self, source: Source) -> list[ToolStatus]:
        return self.manager.check_distribution(self.distribution, self.store.load(), source)

    def use(self, source: Source) -> ToolStatus:
        """Activate a source that does not need a download, if all its programs work."""
        statuses = self._check(source)
        failed = next((status for status in statuses if not status.usable), None)
        if failed is not None:
            raise ManagedError(
                f"That {failed.spec.name} cannot be used, so nothing changed. {failed.error}"
            )
        return self._activate(statuses[0])

    def _activate(self, status: ToolStatus, copy: ManagedCopy | None = None) -> ToolStatus:
        """Choose a source that has just been checked, as a single replacement of the state."""
        current = self._check(self.store.load().chosen)
        self.manager.runner.check_cancelled()
        damaged = any(status.damaged for status in current)
        try:
            self.store.activate(status.source, copy=copy, keep_current=not damaged)
        except OSError as exc:
            raise ManagedError(
                f"Could not save the chosen {self.distribution.label} ({exc.strerror})"
            ) from exc
        return status


@dataclass(frozen=True)
class ToolChanges:
    """Outcome of an operation on one or more tools."""

    # The main program of each distribution whose copy in use changed.
    changed: tuple[ToolStatus, ...] = ()
    failures: tuple[str, ...] = ()


def install_releases(
    manager: ToolManager,
    releases: list[Release],
    log: Callable[[str], None],
    *,
    client: ReleaseClient | None = None,
    errors: UpdateErrors | None = None,
) -> ToolChanges:
    """Install the confirmed releases one by one; a failure does not affect the others.

    Args:
        manager: Checks the downloaded programs.
        releases: What the user confirmed.
        log: Receives the progress.
        client: Reads the releases.
        errors: Where the failures are remembered, when the releases are updates.
    """
    changed, failures = [], []
    for release in releases:
        tool = ManagedTool(manager, client, release.distribution)
        error = None
        try:
            changed.append(tool.install(release, log))
        except (ManagedError, OSError) as exc:
            error = short_error([str(exc)])
            failures.append(f"{release.distribution.label}: {exc}")
            log(f"Could not install {release.title}: {exc}")
        if errors is not None:
            package = manager.programs(release.distribution)[0][0].package
            errors.store(package, error, log)
    return ToolChanges(tuple(changed), tuple(failures))


def recovery_options(manager: ToolManager, distribution: Distribution) -> Recovery:
    """Find the working alternatives to a damaged managed copy, with their real versions."""
    state = manager.store(distribution).load()
    winget = None
    others: list[ToolStatus] = []
    seen: list[str] = []
    for source in (Source("winget"), state.previous, Source()):
        if source is None:
            continue
        found = manager.check_distribution(distribution, state, source)
        # The same copy can be the winget one, the previous one and the first in PATH.
        if not all(status.usable for status in found) or any(
            os.path.samefile(found[0].path, path) for path in seen
        ):
            continue
        seen.append(found[0].path)
        if source.kind == "winget":
            winget = found[0]
        else:
            others.append(found[0])
    return Recovery(winget, tuple(others))
