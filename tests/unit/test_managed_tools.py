"""App-managed yt-dlp: downloads from a local HTTP server, chosen source and integrity."""

import hashlib
import json
import os
import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Self
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import managed_tools, platforms, tool_releases
from youtube_smart_downloader.managed_tools import ManagedTool, install_releases, recovery_options
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tool_releases import (
    ALLOWED_ORIGINS,
    ManagedError,
    Release,
    ReleaseClient,
    _CheckedRedirects,
)
from youtube_smart_downloader.tool_source import (
    DENO_DISTRIBUTION,
    UNREADABLE,
    YT_DLP_DISTRIBUTION,
    Source,
    SourceState,
)
from youtube_smart_downloader.tool_updates import UpdateErrors
from youtube_smart_downloader.tools import YT_DLP, Recovery, ToolManager, ToolStatus

STABLE = Release("stable", "2026.12.12")
NIGHTLY = Release("nightly", "2026.12.18.232715")
NEWER = Release("stable", "2026.12.19")
FILE_NAME = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
PATH_VERSION, WINGET_VERSION = "2026.01.01", "2026.10.26"
BROKEN = b"broken"


def source(release: Release) -> Source:
    return Source("managed", release.channel, release.version)


def executable(release: Release) -> bytes:
    """Synthetic executable whose content is the version it reports."""
    return release.version.encode()


def sha256(release: Release) -> str:
    return hashlib.sha256(executable(release)).hexdigest()


class FakeGitHub(ThreadingHTTPServer):
    """Serve releases like GitHub does: tags and files are behind redirects."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server_port}"
        self.redirect_base = self.base
        self.releases: object = []
        self.files: dict[str, bytes] = {}
        self.declared_length: int | None = None
        self.status = 200
        self.requests: list[str] = []
        self.on_request: Callable[[str], object] = lambda path: None
        for release in (STABLE, NIGHTLY, NEWER):
            self.publish(release, executable(release))
        self.thread = threading.Thread(target=self.serve_forever, args=(0.01,))

    def __enter__(self) -> Self:
        self.thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.shutdown()
        self.thread.join()
        self.server_close()

    def publish(self, release: Release, content: bytes, sums: str | None = None) -> None:
        if sums is None:
            digest = hashlib.sha256(content).hexdigest()
            sums = f"{'0' * 64}  yt-dlp\n{digest}  yt-dlp.exe\n{'1' * 64}  yt-dlp_x86.exe\n"
        folder = f"/{release.repository}/releases/download/{release.tag}/"
        self.files[folder + release.file] = content
        self.files[folder + release.checksums] = sums.encode()


class Handler(BaseHTTPRequestHandler):
    server: FakeGitHub

    def log_message(self, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        server = self.server
        server.requests.append(self.path)
        server.on_request(self.path)
        if server.status != 200:
            self.send_error(server.status)
            return
        rest = self.path.partition("/releases/")[2]
        if self.path.startswith("/assets/"):
            content = server.files.get(self.path.removeprefix("/assets"))
            if content is None:
                self.send_error(404)
                return
            declared = server.declared_length if self.path.endswith((".exe", ".tar.gz")) else None
            self.answer(content, declared or len(content))
        elif self.path.startswith("/api/repos/"):
            content = json.dumps(server.releases).encode()
            self.answer(content, len(content))
        elif rest.startswith("download/"):
            self.redirect(f"{server.redirect_base}/assets{self.path}")
        else:
            self.answer(b"", 0)

    def answer(self, content: bytes, length: int) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        self.wfile.write(content)

    def redirect(self, address: str) -> None:
        self.send_response(302)
        self.send_header("Location", address)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture
def github(windows: None) -> Iterator[FakeGitHub]:
    with FakeGitHub() as server:
        yield server


def entry(tag: str, files: list[str], days: float = 10, **extra: object) -> dict[str, object]:
    """A release as the GitHub API describes it."""
    published = datetime.now(UTC) - timedelta(days=days)
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "published_at": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "assets": [{"name": name, "size": 23_000_000} for name in files],
        **extra,
    }


def add_copy(folder: Path, version: str) -> Path:
    folder.mkdir(parents=True)
    path = folder / FILE_NAME
    path.write_bytes(version.encode())
    path.chmod(0o755)
    return path


class Managed(ManagedTool):
    """Managed copies that remember the executables that ran and the unmanaged copies."""

    executed: list[str]
    foreign: Path
    winget: Path


@pytest.fixture
def managed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, github: FakeGitHub, windows: None
) -> Managed:
    """A computer with a foreign yt-dlp first in PATH and the winget one behind it."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    foreign = add_copy(tmp_path / "venv", PATH_VERSION)
    winget = add_copy(tmp_path / "WinGet/Packages/yt-dlp.yt-dlp_Source", WINGET_VERSION)
    monkeypatch.setenv("PATH", os.pathsep.join([str(foreign.parent), str(winget.parent)]))
    manager = ToolManager(threading.Event(), tmp_path / "managed")
    executed: list[str] = []

    def run(command: list[str], **kwargs: Any) -> str:
        executed.append(command[0])
        content = Path(command[0]).read_bytes()
        if content == BROKEN:
            raise RuntimeError("yt-dlp failed: synthetic")
        return content.decode()

    manager.runner.run = run  # type: ignore[method-assign]
    client = ReleaseClient(
        manager.runner.check_cancelled,
        base=github.base,
        api=github.base + "/api",
        origins=frozenset({github.base}),
    )
    result = Managed(manager, client)
    result.executed, result.foreign, result.winget = executed, foreign, winget
    return result


def active(managed: Managed) -> ToolStatus:
    """Check the chosen yt-dlp without looking for other copies."""
    state = managed.store.load()
    return managed.manager.check_distribution(YT_DLP_DISTRIBUTION, state, state.chosen)[0]


def probe(managed: Managed, monkeypatch: pytest.MonkeyPatch) -> ToolStatus:
    """Check yt-dlp as the application does at startup."""
    with monkeypatch.context() as patch:
        patch.setattr("youtube_smart_downloader.tools.SPECS", (YT_DLP,))
        return managed.manager.probe()[0]


def stored(managed: Managed) -> list[str]:
    """Names in the managed folder, apart from the state file."""
    folder = managed.store.folder
    names = [p.name for p in folder.iterdir()] if folder.exists() else []
    return sorted(name for name in names if name != "state.json")


# Managed channel


def test_only_official_origins_over_https_are_allowed() -> None:
    assert ALLOWED_ORIGINS == {
        "https://github.com",
        "https://api.github.com",
        "https://release-assets.githubusercontent.com",
    }
    assert STABLE.repository == "yt-dlp/yt-dlp"
    assert NIGHTLY.repository == "yt-dlp/yt-dlp-nightly-builds"


@pytest.mark.parametrize("release", [STABLE, NIGHTLY])
def test_release_is_installed_and_activated(
    managed: Managed, github: FakeGitHub, release: Release
) -> None:
    log = Mock()
    status = managed.install(release, log)
    assert status.version == release.version and status.origin == "managed"
    assert active(managed) == status
    assert managed.store.load().previous == Source("path")
    # Both files come from the resolved tag.
    files = [p for p in github.requests if p.startswith(f"/{release.repository}/releases/down")]
    assert len(files) == 2 and all(f"/download/{release.version}/" in p for p in files)
    assert stored(managed) == [f"{release.channel}-{release.version}"]
    assert any("100%" in call.args[0] for call in log.call_args_list)


@pytest.mark.parametrize(
    "sums",
    [
        "",
        f"{'0' * 64}  yt-dlp.exe\n",
        f"{sha256(STABLE)}  yt-dlp_x86.exe\n",
        f"{sha256(STABLE)}  other/yt-dlp.exe\n",
        f"{sha256(STABLE)}  .././yt-dlp.exe\n",
        "short  yt-dlp.exe\n",
        f"{sha256(STABLE)}  yt-dlp.exe\n{'0' * 64}  yt-dlp.exe\n",
    ],
)
def test_missing_or_different_checksum_is_discarded_without_running_it(
    managed: Managed, github: FakeGitHub, sums: str
) -> None:
    github.publish(STABLE, executable(STABLE), sums)
    with pytest.raises(ManagedError, match="checksum"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []
    assert active(managed).version == PATH_VERSION


def test_truncated_download_is_rejected(managed: Managed, github: FakeGitHub) -> None:
    github.declared_length = 1000
    with pytest.raises(ManagedError, match="interrupted"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []


def test_oversized_download_is_stopped(managed: Managed, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(managed_tools, "DOWNLOAD_LIMIT_BYTES", 5)
    with pytest.raises(ManagedError, match="larger"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []


def test_download_has_a_total_time_limit(managed: Managed, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool_releases, "DOWNLOAD_TIMEOUT_SECONDS", -1.0)
    with pytest.raises(ManagedError, match="too long"):
        managed.install(STABLE, Mock())


def test_cancelled_download_leaves_nothing_behind(managed: Managed, github: FakeGitHub) -> None:
    def cancel(path: str) -> None:
        if path.startswith("/assets") and path.endswith(".exe"):
            managed.manager.runner.cancel_event.set()

    github.on_request = cancel
    with pytest.raises(Cancelled):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []
    assert active(managed).version == PATH_VERSION


@pytest.mark.parametrize(
    "content,message", [(BROKEN, "does not work"), (b"2026.12.11", "different version")]
)
def test_verified_file_that_is_not_the_expected_release_is_rejected(
    managed: Managed, github: FakeGitHub, content: bytes, message: str
) -> None:
    github.publish(STABLE, content)
    with pytest.raises(ManagedError, match=message):
        managed.install(STABLE, Mock())
    assert stored(managed) == [] and active(managed).version == PATH_VERSION


def test_interrupted_activation_keeps_the_previous_copy(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.install(STABLE, Mock())
    with monkeypatch.context() as patch:
        patch.setattr(
            "youtube_smart_downloader.tool_source.atomic_text",
            Mock(side_effect=OSError(28, "No space left on device", "C:/private/state.json")),
        )
        with pytest.raises(ManagedError) as error:
            managed.install(NIGHTLY, Mock())
    assert "private" not in str(error.value)
    assert active(managed).version == STABLE.version
    managed.install(NIGHTLY, Mock())
    assert active(managed).version == NIGHTLY.version


def test_redirect_to_another_origin_is_rejected_before_connecting(
    managed: Managed, github: FakeGitHub
) -> None:
    with FakeGitHub() as other:
        github.redirect_base = other.base
        with pytest.raises(ManagedError, match="unexpected address"):
            managed.install(STABLE, Mock())
        assert other.requests == [] and stored(managed) == []


@pytest.mark.parametrize("address", ["http://github.com/x", "https://github.com.evil.test/x"])
def test_redirect_must_keep_https_and_the_exact_host(address: str) -> None:
    handler = _CheckedRedirects(ALLOWED_ORIGINS)
    with pytest.raises(ManagedError, match="unexpected address"):
        handler.redirect_request(Mock(), Mock(), 302, "", Mock(), address)


@pytest.mark.parametrize("tag", ["../../evil", "2026.12.12-beta", "v1", "2026.12.12/../x"])
def test_unrecognized_tag_is_ignored(managed: Managed, github: FakeGitHub, tag: str) -> None:
    github.releases = [entry(tag, [STABLE.file, STABLE.checksums])]
    assert managed.client.releases(YT_DLP_DISTRIBUTION, "stable") == []


@pytest.mark.parametrize("status,message", [(404, "HTTP 404"), (429, "limiting requests")])
def test_github_errors_are_explained(
    managed: Managed, github: FakeGitHub, status: int, message: str
) -> None:
    github.status = status
    with pytest.raises(ManagedError, match=message):
        managed.client.releases(YT_DLP_DISTRIBUTION, "stable")


def test_unreachable_github_is_explained_without_addresses(managed: Managed) -> None:
    managed.client.api = "http://127.0.0.1:1"
    with pytest.raises(ManagedError) as error:
        managed.client.releases(YT_DLP_DISTRIBUTION, "stable")
    assert "127.0.0.1" not in str(error.value)


def test_download_is_not_available_without_files_for_the_computer(
    managed: Managed, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(platforms, "can_download_tools", lambda: False)
    with pytest.raises(ManagedError, match="for this computer"):
        managed.install(STABLE, Mock())
    assert github.requests == []


def test_checking_tools_never_contacts_github(
    managed: Managed, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.install(STABLE, Mock())
    github.requests.clear()
    assert probe(managed, monkeypatch).usable
    assert github.requests == []


# Chosen source


def test_without_a_choice_the_first_copy_in_path_is_used(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    status = probe(managed, monkeypatch)
    assert status.version == PATH_VERSION and status.origin == "other"
    assert not managed.store.folder.exists()


def test_managed_source_is_preferred_to_path(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.install(STABLE, Mock())
    status = probe(managed, monkeypatch)
    assert status.version == STABLE.version and status.origin == "managed"
    assert [copy.origin for copy in status.other_copies] == ["other", "winget"]
    assert status.shadows_winget


def test_winget_source_is_used_even_behind_another_copy(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert managed.use(Source("winget")).version == WINGET_VERSION
    status = probe(managed, monkeypatch)
    assert status.version == WINGET_VERSION and status.origin == "winget"
    assert not status.shadows_winget
    assert [copy.origin for copy in status.other_copies] == ["other"]


def test_missing_winget_source_is_a_missing_tool_and_not_a_silent_switch(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.use(Source("winget"))
    managed.winget.unlink()
    status = probe(managed, monkeypatch)
    assert not status.usable and not status.damaged and status.path == ""
    assert "winget was not found" in status.error


def test_active_and_previous_copies_are_kept(managed: Managed) -> None:
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.12"]
    (managed.store.folder / "download-old.exe").write_bytes(b"")
    (managed.store.folder / "unrelated").mkdir()
    managed.install(NEWER, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.19", "unrelated"]
    assert managed.store.load().previous == source(NIGHTLY)


def test_failed_installation_does_not_delete_older_copies(
    managed: Managed, github: FakeGitHub
) -> None:
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    github.publish(NEWER, BROKEN)
    with pytest.raises(ManagedError):
        managed.install(NEWER, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.12"]


def test_go_back_and_undo_without_network(managed: Managed, github: FakeGitHub) -> None:
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    github.requests.clear()
    assert managed.go_back().version == STABLE.version
    assert active(managed).version == STABLE.version
    assert managed.go_back().version == NIGHTLY.version
    assert active(managed).version == NIGHTLY.version
    assert github.requests == []


def test_go_back_to_path_and_return(managed: Managed) -> None:
    managed.install(STABLE, Mock())
    status = managed.go_back()
    assert status.version == PATH_VERSION and status.origin == "other"
    assert managed.go_back().version == STABLE.version


def test_go_back_rejects_an_unusable_source(managed: Managed) -> None:
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    altered = managed.store.path(source(STABLE))
    altered.write_bytes(b"altered")
    managed.executed.clear()
    before = managed.store.load()
    with pytest.raises(ManagedError, match="nothing changed.*changed after installation"):
        managed.go_back()
    assert managed.store.load() == before
    assert str(altered) not in managed.executed


def test_go_back_needs_a_previous_source(managed: Managed) -> None:
    with pytest.raises(ManagedError, match="no previous"):
        managed.go_back()


def test_stored_release_is_activated_again_without_downloading(
    managed: Managed, github: FakeGitHub
) -> None:
    managed.install(STABLE, Mock())
    managed.go_back()
    github.requests.clear()
    assert managed.install(STABLE, Mock()).version == STABLE.version
    assert github.requests == []


# Integrity in use


def test_altered_copy_is_not_executed(managed: Managed, monkeypatch: pytest.MonkeyPatch) -> None:
    managed.install(STABLE, Mock())
    # "yt-dlp -U" replaces the file with another one that also works.
    managed.store.path(source(STABLE)).write_bytes(executable(NEWER))
    managed.executed.clear()
    status = probe(managed, monkeypatch)
    assert status.damaged and "changed after installation" in status.error
    assert managed.executed == []


def test_missing_or_broken_copy_is_damaged(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.install(STABLE, Mock())
    with monkeypatch.context() as patch:
        patch.setattr(managed.manager.runner, "run", Mock(side_effect=RuntimeError("cannot start")))
        assert active(managed).damaged
    managed.store.path(source(STABLE)).unlink()
    status = probe(managed, monkeypatch)
    assert status.damaged and "missing" in status.error
    assert str(managed.store.folder) not in status.error


def write_state(managed: Managed, text: str) -> None:
    managed.store.folder.mkdir(parents=True)
    managed.store.state_path.write_text(text, encoding="utf-8")


VALID_STATE = {
    "schema": 1,
    "chosen": {"kind": "managed", "channel": "stable", "version": "2026.12.12"},
    "previous": {"kind": "path", "channel": None, "version": ""},
    "copies": [{"channel": "stable", "version": "2026.12.12", "sha256": "0" * 64}],
}


def test_valid_state_is_read(managed: Managed) -> None:
    write_state(managed, json.dumps(VALID_STATE))
    assert managed.store.load().chosen == source(STABLE)


@pytest.mark.parametrize(
    "change",
    [
        {"schema": 3},
        {"chosen": {"kind": "other", "channel": None, "version": ""}},
        {"chosen": {"kind": "managed", "channel": "stable", "version": "../.."}},
        {"copies": []},
        {"copies": [{"channel": "stable", "version": "../..", "sha256": "0" * 64}]},
        {"copies": [{"channel": "stable", "version": "2026.12.12", "sha256": "0"}]},
        {"copies": [{"channel": "stable", "version": 1, "sha256": "0" * 64}]},
        {"previous": 1},
    ],
)
def test_invalid_state_blocks_instead_of_switching(
    managed: Managed, monkeypatch: pytest.MonkeyPatch, change: dict[str, Any]
) -> None:
    write_state(managed, json.dumps(VALID_STATE | change))
    assert managed.store.load() == UNREADABLE
    status = probe(managed, monkeypatch)
    assert status.damaged and managed.executed == []
    # The winget and PATH copies can still be offered.
    options = recovery_options(managed.manager, YT_DLP_DISTRIBUTION)
    assert options.winget and options.winget.version == WINGET_VERSION
    assert [other.version for other in options.others] == [PATH_VERSION]


@pytest.mark.parametrize("content", ["", "not json", "[]", "null"])
def test_corrupt_state_can_be_replaced(managed: Managed, content: str) -> None:
    write_state(managed, content)
    assert active(managed).damaged
    managed.use(Source("winget"))
    assert active(managed).version == WINGET_VERSION
    # The damaged choice is not something to go back to.
    assert managed.store.load().previous == Source("path")


def test_damaged_copy_is_reinstalled_and_keeps_its_previous_source(managed: Managed) -> None:
    managed.install(STABLE, Mock())
    managed.store.path(source(STABLE)).write_bytes(b"altered")
    assert managed.install(STABLE, Mock()).version == STABLE.version
    assert active(managed).usable
    assert managed.store.load().previous == Source("path")


def test_replacing_a_damaged_copy_forgets_it(managed: Managed) -> None:
    managed.install(STABLE, Mock())
    managed.store.path(source(STABLE)).unlink()
    managed.use(Source("winget"))
    assert managed.store.load() == SourceState(Source("winget"), Source("path"))
    assert stored(managed) == []


def damage(managed: Managed, monkeypatch: pytest.MonkeyPatch) -> ToolStatus:
    """Alter the active copy and check it as the application does."""
    managed.store.path(managed.store.load().chosen).write_bytes(b"altered")
    return managed.manager.inspect_copies([probe(managed, monkeypatch)])[0]


def test_recovery_only_offers_working_sources(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    managed.install(STABLE, Mock())
    managed.winget.write_bytes(BROKEN)
    managed.foreign.write_bytes(BROKEN)
    damage(managed, monkeypatch)
    assert recovery_options(managed.manager, YT_DLP_DISTRIBUTION) == Recovery()


def test_recovery_does_not_offer_the_winget_copy_twice(
    managed: Managed, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(managed.winget.parent))
    managed.install(STABLE, Mock())
    damage(managed, monkeypatch)
    options = recovery_options(managed.manager, YT_DLP_DISTRIBUTION)
    assert options.winget and options.others == ()


def test_one_failed_installation_does_not_affect_the_others(
    managed: Managed, github: FakeGitHub, tmp_path: Path
) -> None:
    errors = UpdateErrors(tmp_path / "errors.json")
    deno = Release("stable", "2.9.10", DENO_DISTRIBUTION)
    changes = install_releases(
        managed.manager, [deno, STABLE], Mock(), client=managed.client, errors=errors
    )
    assert [status.version for status in changes.changed] == [STABLE.version]
    assert len(changes.failures) == 1 and changes.failures[0].startswith("Deno: ")
    assert active(managed).version == STABLE.version
    assert [error.package for error in errors.load()] == ["DenoLand.Deno"]
