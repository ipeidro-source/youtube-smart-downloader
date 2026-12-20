"""App-managed yt-dlp: downloads from a local HTTP server, chosen source and integrity."""

import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock

import pytest

from youtube_smart_downloader import managed_yt_dlp
from youtube_smart_downloader.managed_yt_dlp import (
    ALLOWED_ORIGINS,
    ManagedError,
    ManagedYtDlp,
    Release,
    ReleaseClient,
    recovery_options,
)
from youtube_smart_downloader.processes import Cancelled
from youtube_smart_downloader.tools import SPECS, YT_DLP, Recovery, ToolManager, ToolStatus
from youtube_smart_downloader.yt_dlp_source import UNREADABLE, Source, SourceState, SourceStore

STABLE = Release("stable", "2026.12.12")
NIGHTLY = Release("nightly", "2026.12.18.232715")
NEWER = Release("stable", "2026.12.19")
FILE_NAME = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
PATH_VERSION, WINGET_VERSION = "2026.01.01", "2026.10.26"
BROKEN = b"broken"


def source(release):
    return Source("managed", release.channel, release.version)


def executable(release):
    """Synthetic executable whose content is the version it reports."""
    return release.version.encode()


def sha256(release):
    return hashlib.sha256(executable(release)).hexdigest()


class FakeGitHub(ThreadingHTTPServer):
    """Serve releases like GitHub does: tags and files are behind redirects."""

    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server_port}"
        self.redirect_base = self.base
        self.latest = {STABLE.repository: STABLE.version, NIGHTLY.repository: NIGHTLY.version}
        self.files = {}
        self.declared_length = None
        self.status = 200
        self.requests = []
        self.on_request = lambda path: None
        for release in (STABLE, NIGHTLY, NEWER):
            self.publish(release, executable(release))
        self.thread = threading.Thread(target=self.serve_forever, args=(0.01,))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.shutdown()
        self.thread.join()
        self.server_close()

    def publish(self, release, content, sums=None):
        if sums is None:
            digest = hashlib.sha256(content).hexdigest()
            sums = f"{'0' * 64}  yt-dlp\n{digest}  yt-dlp.exe\n{'1' * 64}  yt-dlp_x86.exe\n"
        folder = f"/{release.repository}/releases/download/{release.version}/"
        self.files[folder + "yt-dlp.exe"] = content
        self.files[folder + "SHA2-256SUMS"] = sums.encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        server.requests.append(self.path)
        server.on_request(self.path)
        if server.status != 200:
            self.send_error(server.status)
            return
        repository, _, rest = self.path.removeprefix("/").partition("/releases/")
        if self.path.startswith("/assets/"):
            content = server.files[self.path.removeprefix("/assets")]
            declared = server.declared_length if self.path.endswith(".exe") else None
            self.answer(content, declared or len(content))
        elif rest == "latest":
            self.redirect(f"{server.base}/{repository}/releases/tag/{server.latest[repository]}")
        elif rest.startswith("download/"):
            self.redirect(f"{server.redirect_base}/assets{self.path}")
        else:
            self.answer(b"", 0)

    def answer(self, content, length):
        self.send_response(200)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        self.wfile.write(content)

    def redirect(self, address):
        self.send_response(302)
        self.send_header("Location", address)
        self.send_header("Content-Length", "0")
        self.end_headers()


@pytest.fixture
def github():
    with FakeGitHub() as server:
        yield server


def add_copy(folder, version):
    folder.mkdir(parents=True)
    path = folder / FILE_NAME
    path.write_bytes(version.encode())
    path.chmod(0o755)
    return path


@pytest.fixture
def managed(monkeypatch, tmp_path, github):
    """A computer with a foreign yt-dlp first in PATH and the winget one behind it."""
    monkeypatch.setattr(managed_yt_dlp, "windows_supported", lambda: True)
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    (tmp_path / "cwd").mkdir()
    monkeypatch.chdir(tmp_path / "cwd")
    foreign = add_copy(tmp_path / "venv", PATH_VERSION)
    winget = add_copy(tmp_path / "WinGet/Packages/yt-dlp.yt-dlp_Source", WINGET_VERSION)
    monkeypatch.setenv("PATH", os.pathsep.join([str(foreign.parent), str(winget.parent)]))
    manager = ToolManager(
        threading.Event(), tmp_path / "updates.json", SourceStore(tmp_path / "managed")
    )
    executed = []

    def run(command, **kwargs):
        executed.append(command[0])
        content = Path(command[0]).read_bytes()
        if content == BROKEN:
            raise RuntimeError("yt-dlp failed: synthetic")
        return content.decode()

    manager.runner.run = run
    client = ReleaseClient(
        manager.runner.check_cancelled, base=github.base, origins=frozenset({github.base})
    )
    result = ManagedYtDlp(manager, client)
    result.executed, result.foreign, result.winget = executed, foreign, winget
    return result


def active(managed):
    """Check the chosen yt-dlp without looking for other copies."""
    state = managed.store.load()
    return managed.manager.check_yt_dlp(state, state.chosen)


def probe(managed, monkeypatch):
    """Check yt-dlp as the application does at startup."""
    with monkeypatch.context() as patch:
        patch.setattr("youtube_smart_downloader.tools.SPECS", (YT_DLP,))
        return managed.manager.probe()[0]


def stored(managed):
    """Names in the managed folder, apart from the state file."""
    folder = managed.store.folder
    names = [p.name for p in folder.iterdir()] if folder.exists() else []
    return sorted(name for name in names if name != "state.json")


# Managed channel


def test_only_official_origins_over_https_are_allowed():
    assert ALLOWED_ORIGINS == {
        "https://github.com",
        "https://release-assets.githubusercontent.com",
    }
    assert STABLE.repository == "yt-dlp/yt-dlp"
    assert NIGHTLY.repository == "yt-dlp/yt-dlp-nightly-builds"


@pytest.mark.parametrize("release", [STABLE, NIGHTLY])
def test_latest_release_is_installed_and_activated(managed, github, release):
    assert managed.client.latest(release.channel) == release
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
        "short  yt-dlp.exe\n",
        f"{sha256(STABLE)}  yt-dlp.exe\n{'0' * 64}  yt-dlp.exe\n",
    ],
)
def test_missing_or_different_checksum_is_discarded_without_running_it(managed, github, sums):
    github.publish(STABLE, executable(STABLE), sums)
    with pytest.raises(ManagedError, match="checksum"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []
    assert active(managed).version == PATH_VERSION


def test_truncated_download_is_rejected(managed, github):
    github.declared_length = 1000
    with pytest.raises(ManagedError, match="interrupted"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []


def test_oversized_download_is_stopped(managed, monkeypatch):
    monkeypatch.setattr(managed_yt_dlp, "EXECUTABLE_LIMIT_BYTES", 5)
    with pytest.raises(ManagedError, match="larger"):
        managed.install(STABLE, Mock())
    assert managed.executed == [] and stored(managed) == []


def test_download_has_a_total_time_limit(managed, monkeypatch):
    monkeypatch.setattr(managed_yt_dlp, "DOWNLOAD_TIMEOUT_SECONDS", -1.0)
    with pytest.raises(ManagedError, match="too long"):
        managed.install(STABLE, Mock())


def test_cancelled_download_leaves_nothing_behind(managed, github):
    def cancel(path):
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
    managed, github, content, message
):
    github.publish(STABLE, content)
    with pytest.raises(ManagedError, match=message):
        managed.install(STABLE, Mock())
    assert stored(managed) == [] and active(managed).version == PATH_VERSION


def test_interrupted_activation_keeps_the_previous_copy(managed, monkeypatch):
    managed.install(STABLE, Mock())
    with monkeypatch.context() as patch:
        patch.setattr(
            "youtube_smart_downloader.yt_dlp_source.atomic_text",
            Mock(side_effect=OSError(28, "No space left on device", "C:/private/state.json")),
        )
        with pytest.raises(ManagedError) as error:
            managed.install(NIGHTLY, Mock())
    assert "private" not in str(error.value)
    assert active(managed).version == STABLE.version
    managed.install(NIGHTLY, Mock())
    assert active(managed).version == NIGHTLY.version


def test_redirect_to_another_origin_is_rejected_before_connecting(managed, github):
    with FakeGitHub() as other:
        github.redirect_base = other.base
        with pytest.raises(ManagedError, match="unexpected address"):
            managed.install(STABLE, Mock())
        assert other.requests == [] and stored(managed) == []


@pytest.mark.parametrize("address", ["http://github.com/x", "https://github.com.evil.test/x"])
def test_redirect_must_keep_https_and_the_exact_host(address):
    handler = managed_yt_dlp._CheckedRedirects(ALLOWED_ORIGINS)
    with pytest.raises(ManagedError, match="unexpected address"):
        handler.redirect_request(Mock(), Mock(), 302, "", Mock(), address)


@pytest.mark.parametrize("tag", ["../../evil", "2026.12.12-beta", "v1", "2026.12.12/../x"])
def test_unrecognized_tag_is_rejected(managed, github, tag):
    github.latest[STABLE.repository] = tag
    with pytest.raises(ManagedError, match="recognized"):
        managed.client.latest("stable")


@pytest.mark.parametrize("status,message", [(404, "HTTP 404"), (429, "limiting requests")])
def test_github_errors_are_explained(managed, github, status, message):
    github.status = status
    with pytest.raises(ManagedError, match=message):
        managed.client.latest("stable")


def test_unreachable_github_is_explained_without_addresses(managed):
    managed.client.base = "http://127.0.0.1:1"
    with pytest.raises(ManagedError) as error:
        managed.client.latest("stable")
    assert "127.0.0.1" not in str(error.value)


def test_download_is_only_available_on_windows(managed, github, monkeypatch):
    monkeypatch.setattr(managed_yt_dlp, "windows_supported", lambda: False)
    with pytest.raises(ManagedError, match="Windows"):
        managed.install(STABLE, Mock())
    assert github.requests == []


def test_checking_tools_never_contacts_github(managed, github, monkeypatch):
    managed.install(STABLE, Mock())
    github.requests.clear()
    assert probe(managed, monkeypatch).usable
    assert github.requests == []


# Chosen source


def test_without_a_choice_the_first_copy_in_path_is_used(managed, monkeypatch):
    status = probe(managed, monkeypatch)
    assert status.version == PATH_VERSION and status.origin == "other"
    assert not managed.store.folder.exists()


def test_managed_source_is_preferred_to_path(managed, monkeypatch):
    managed.install(STABLE, Mock())
    status = probe(managed, monkeypatch)
    assert status.version == STABLE.version and status.origin == "managed"
    assert [copy.origin for copy in status.other_copies] == ["other", "winget"]
    assert status.shadows_winget


def test_winget_source_is_used_even_behind_another_copy(managed, monkeypatch):
    assert managed.use_winget().version == WINGET_VERSION
    status = probe(managed, monkeypatch)
    assert status.version == WINGET_VERSION and status.origin == "winget"
    assert not status.shadows_winget
    assert [copy.origin for copy in status.other_copies] == ["other"]


def test_missing_winget_source_is_a_missing_tool_and_not_a_silent_switch(managed, monkeypatch):
    managed.use_winget()
    managed.winget.unlink()
    status = probe(managed, monkeypatch)
    assert not status.usable and not status.damaged and status.path == ""
    assert "winget was not found" in status.error


def test_active_and_previous_copies_are_kept(managed):
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.12"]
    (managed.store.folder / "download-old.exe").write_bytes(b"")
    (managed.store.folder / "unrelated").mkdir()
    managed.install(NEWER, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.19", "unrelated"]
    assert managed.store.load().previous == source(NIGHTLY)


def test_failed_installation_does_not_delete_older_copies(managed, github):
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    github.publish(NEWER, BROKEN)
    with pytest.raises(ManagedError):
        managed.install(NEWER, Mock())
    assert stored(managed) == ["nightly-2026.12.18.232715", "stable-2026.12.12"]


def test_go_back_and_undo_without_network(managed, github):
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    github.requests.clear()
    assert managed.go_back().version == STABLE.version
    assert active(managed).version == STABLE.version
    assert managed.go_back().version == NIGHTLY.version
    assert active(managed).version == NIGHTLY.version
    assert github.requests == []


def test_go_back_to_path_and_return(managed):
    managed.install(STABLE, Mock())
    status = managed.go_back()
    assert status.version == PATH_VERSION and status.origin == "other"
    assert managed.go_back().version == STABLE.version


def test_go_back_rejects_an_unusable_source(managed):
    managed.install(STABLE, Mock())
    managed.install(NIGHTLY, Mock())
    altered = managed.store.path(source(STABLE))
    altered.write_bytes(b"altered")
    before = managed.store.load()
    with pytest.raises(ManagedError, match="nothing changed.*changed after installation"):
        managed.go_back()
    assert managed.store.load() == before
    assert managed.executed.count(str(altered)) == 1  # Only when NIGHTLY replaced it.


def test_go_back_needs_a_previous_source(managed):
    with pytest.raises(ManagedError, match="no previous"):
        managed.go_back()


def test_stored_release_is_activated_again_without_downloading(managed, github):
    managed.install(STABLE, Mock())
    managed.go_back()
    github.requests.clear()
    assert managed.install(STABLE, Mock()).version == STABLE.version
    assert github.requests == []


# Integrity in use


def test_altered_copy_is_not_executed(managed, monkeypatch):
    managed.install(STABLE, Mock())
    # "yt-dlp -U" replaces the file with another one that also works.
    managed.store.path(source(STABLE)).write_bytes(executable(NEWER))
    managed.executed.clear()
    status = probe(managed, monkeypatch)
    assert status.damaged and "changed after installation" in status.error
    assert managed.executed == []


def test_missing_or_broken_copy_is_damaged(managed, monkeypatch):
    managed.install(STABLE, Mock())
    with monkeypatch.context() as patch:
        patch.setattr(managed.manager.runner, "run", Mock(side_effect=RuntimeError("cannot start")))
        assert active(managed).damaged
    managed.store.path(source(STABLE)).unlink()
    status = probe(managed, monkeypatch)
    assert status.damaged and "missing" in status.error
    assert str(managed.store.folder) not in status.error


def write_state(managed, text):
    managed.store.folder.mkdir()
    managed.store.state_path.write_text(text, encoding="utf-8")


VALID_STATE = {
    "schema": 1,
    "chosen": {"kind": "managed", "channel": "stable", "version": "2026.12.12"},
    "previous": {"kind": "path", "channel": None, "version": ""},
    "copies": [{"channel": "stable", "version": "2026.12.12", "sha256": "0" * 64}],
}


def test_valid_state_is_read(managed):
    write_state(managed, json.dumps(VALID_STATE))
    assert managed.store.load().chosen == source(STABLE)


@pytest.mark.parametrize(
    "change",
    [
        {"schema": 2},
        {"chosen": {"kind": "other", "channel": None, "version": ""}},
        {"chosen": {"kind": "managed", "channel": "stable", "version": "../.."}},
        {"copies": []},
        {"copies": [{"channel": "stable", "version": "../..", "sha256": "0" * 64}]},
        {"copies": [{"channel": "stable", "version": "2026.12.12", "sha256": "0"}]},
        {"copies": [{"channel": "stable", "version": 1, "sha256": "0" * 64}]},
        {"previous": 1},
    ],
)
def test_invalid_state_blocks_instead_of_switching(managed, monkeypatch, change):
    write_state(managed, json.dumps(VALID_STATE | change))
    assert managed.store.load() == UNREADABLE
    status = probe(managed, monkeypatch)
    assert status.damaged and managed.executed == []
    # The winget and PATH copies can still be offered.
    (status,) = managed.manager.inspect_copies([status])
    options = recovery_options(managed.manager, status)
    assert options.winget and options.winget.version == WINGET_VERSION
    assert options.previous and options.previous.version == PATH_VERSION


@pytest.mark.parametrize("content", ["", "not json", "[]", "null"])
def test_corrupt_state_can_be_replaced(managed, content):
    write_state(managed, content)
    assert active(managed).damaged
    managed.use_winget()
    assert active(managed).version == WINGET_VERSION
    # The damaged choice is not something to go back to.
    assert managed.store.load().previous == Source("path")


def test_damaged_copy_is_reinstalled_and_keeps_its_previous_source(managed):
    managed.install(STABLE, Mock())
    managed.store.path(source(STABLE)).write_bytes(b"altered")
    assert managed.install(STABLE, Mock()).version == STABLE.version
    assert active(managed).usable
    assert managed.store.load().previous == Source("path")


def test_replacing_a_damaged_copy_forgets_it(managed):
    managed.install(STABLE, Mock())
    managed.store.path(source(STABLE)).unlink()
    managed.use_winget()
    assert managed.store.load() == SourceState(Source("winget"), Source("path"))
    assert stored(managed) == []


def damage(managed, monkeypatch):
    """Alter the active copy and check it as the application does."""
    managed.store.path(managed.store.load().chosen).write_bytes(b"altered")
    return managed.manager.inspect_copies([probe(managed, monkeypatch)])[0]


def test_recovery_only_offers_working_sources(managed, monkeypatch):
    managed.install(STABLE, Mock())
    managed.winget.write_bytes(BROKEN)
    managed.foreign.write_bytes(BROKEN)
    assert recovery_options(managed.manager, damage(managed, monkeypatch)) == Recovery()


def test_recovery_does_not_offer_the_winget_copy_twice(managed, monkeypatch):
    monkeypatch.setenv("PATH", str(managed.winget.parent))
    managed.install(STABLE, Mock())
    options = recovery_options(managed.manager, damage(managed, monkeypatch))
    assert options.winget and options.previous is None


def test_repair_does_not_replace_a_damaged_managed_copy_with_winget(managed, monkeypatch):
    monkeypatch.setattr("youtube_smart_downloader.tools.windows_supported", lambda: True)
    monkeypatch.setattr("shutil.which", lambda name, **kwargs: name)
    managed.manager.run_winget = Mock()
    damaged = ToolStatus(YT_DLP, "/managed", error="damaged", source=source(STABLE))
    managed.manager.install_missing([damaged, ToolStatus(SPECS[3], error="Not found")], Mock())
    assert [c.args[1] for c in managed.manager.run_winget.call_args_list] == ["DenoLand.Deno"]
