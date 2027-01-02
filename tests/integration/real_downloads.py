"""Real downloads of the tools from GitHub, and temporal ranges over HTTPS with them.

The name of this file leaves it out of every run that does not name it, because GitHub or the
network can fail without any error in the application. Run it when something about the tools
changes: see docs/development.md. It downloads about 200 MB, and never uses YouTube.
"""

import os
import threading
from collections.abc import Iterator

import pytest
from test_https import (
    certificate,
    server,
    test_range_is_downloaded_from_a_trusted_server,
    test_range_is_rejected_if_the_certificate_is_not_valid,
    trusted,
)

from youtube_smart_downloader.managed_tools import install_releases
from youtube_smart_downloader.tool_releases import ReleaseCatalog, ReleaseClient
from youtube_smart_downloader.tools import ToolManager, ToolPaths, ToolStatus

__all__ = [
    "certificate",
    "server",
    "test_range_is_downloaded_from_a_trusted_server",
    "test_range_is_rejected_if_the_certificate_is_not_valid",
    "trusted",
]


@pytest.fixture(scope="module")
def manager(tmp_path_factory: pytest.TempPathFactory) -> ToolManager:
    """Download every tool as the application does. It starts before the network is closed."""
    folder = tmp_path_factory.mktemp("tools")
    manager = ToolManager(threading.Event(), folder)
    client = ReleaseClient(manager.runner.check_cancelled)
    catalog = ReleaseCatalog(client, folder / "releases.json")
    releases = [catalog.required(distribution) for distribution in manager.stores]
    changes = install_releases(manager, releases, print, client=client)
    assert changes.failures == ()
    return manager


@pytest.fixture
def statuses(manager: ToolManager, monkeypatch: pytest.MonkeyPatch) -> Iterator[list[ToolStatus]]:
    with monkeypatch.context() as patch:
        patch.setenv("PATH", "")
        yield manager.probe()


@pytest.fixture
def tools(statuses: list[ToolStatus]) -> ToolPaths:
    return ToolPaths.active(statuses)


def test_every_tool_works_without_others_in_path(statuses: list[ToolStatus]) -> None:
    for status in statuses:
        print(status.spec.name, status.version, status.error)
    assert all(status.usable and status.origin == "managed" for status in statuses)


def test_ffmpeg_trusts_in_the_certificates_of_the_system(
    manager: ToolManager, tools: ToolPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in list(os.environ):
        if name.lower().endswith("_proxy") or name == "SSL_CERT_FILE":
            monkeypatch.delenv(name)
    command = [tools.ffmpeg, "-v", "error", "-f", "data", "-i", "https://github.com/robots.txt"]
    output = manager.runner.run(
        [*command, "-map", "0", "-c", "copy", "-f", "data", "-"], capture_all=True, timeout=60
    )
    assert "User-agent" in output
