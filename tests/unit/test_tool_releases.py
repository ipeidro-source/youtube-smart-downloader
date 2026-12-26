"""Discovery of releases with a local GitHub API: what is offered, when, and its cache."""

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from test_managed_tools import FakeGitHub, Managed, entry, github, managed

from youtube_smart_downloader import tool_releases
from youtube_smart_downloader.tool_releases import (
    WAITING_PERIOD,
    ManagedError,
    Release,
    ReleaseCatalog,
    ReleaseClient,
    newest,
    version_number,
)
from youtube_smart_downloader.tool_source import (
    DENO_DISTRIBUTION,
    FFMPEG_DISTRIBUTION,
    YT_DLP_DISTRIBUTION,
    Source,
)
from youtube_smart_downloader.tool_updates import UpdateErrors, find_releases, pending_updates
from youtube_smart_downloader.tools import SPECS, YT_DLP, ToolStatus

__all__ = ["github", "managed"]

YT_DLP_FILES = ["yt-dlp.exe", "SHA2-256SUMS"]


def ffmpeg_files(*versions: str) -> list[str]:
    """Files of a daily build: development and stable versions, in several variants."""
    files = ["checksums.sha256", "ffmpeg-N-129410-g7deb6639f9-win64-gpl-shared.zip"]
    for version in versions:
        branch = version.removeprefix("n").split("-")[0]
        branch = ".".join(branch.split(".")[:2])
        files += [
            f"ffmpeg-{version}-{variant}-{branch}.zip"
            for variant in ("win64-gpl-shared", "win64-gpl", "linux64-gpl-shared")
        ]
    return files


@pytest.fixture
def catalog(managed: Managed, tmp_path: Path) -> ReleaseCatalog:
    return ReleaseCatalog(managed.client, tmp_path / "releases.json")


def in_use(version: str, spec: Any = YT_DLP, channel: Any = "stable") -> ToolStatus:
    return ToolStatus(spec, "/tool", version, source=Source("managed", channel, version))


def test_newest_release_that_has_been_public_for_three_days_is_offered(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    github.releases = [
        entry("2026.12.20", YT_DLP_FILES, days=2.9),
        entry("2026.12.12", YT_DLP_FILES, days=3.1),
        entry("2026.11.30", YT_DLP_FILES, days=20),
    ]
    release = catalog.eligible(YT_DLP_DISTRIBUTION, "stable")
    assert release is not None and release.version == "2026.12.12"
    assert release.size == 23_000_000
    # "Try latest" does not wait.
    latest = newest(
        catalog.client.releases(YT_DLP_DISTRIBUTION, "stable"), datetime.now(UTC), timedelta(0)
    )
    assert latest is not None and latest.version == "2026.12.20"


@pytest.mark.parametrize(
    "release",
    [
        entry("2026.12.12", YT_DLP_FILES, draft=True),
        entry("2026.12.12", YT_DLP_FILES, prerelease=True),
        entry("2026.12.12", ["yt-dlp.exe"]),
        entry("2026.12.12", ["SHA2-256SUMS"]),
        entry("2026.12.12", YT_DLP_FILES, days=1),
    ],
)
def test_release_that_cannot_be_offered_is_explained(
    catalog: ReleaseCatalog, github: FakeGitHub, release: dict[str, object]
) -> None:
    github.releases = [release]
    with pytest.raises(ManagedError, match="public for 3 days"):
        catalog.required(YT_DLP_DISTRIBUTION)


def test_nightly_releases_come_from_their_repository(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    github.releases = [entry("2026.12.18.232715", YT_DLP_FILES, prerelease=True)]
    release = catalog.eligible(YT_DLP_DISTRIBUTION, "nightly")
    assert release is not None and release.channel == "nightly"
    assert "/yt-dlp/yt-dlp-nightly-builds/" in github.requests[0]


def test_ffmpeg_uses_the_highest_stable_branch_of_a_dated_build(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    files = ffmpeg_files("n8.1.3-1018-g945159fc5b", "n10.0-7-gb19b76de55", "n9.1-2-gaaaaaaaaaa")
    github.releases = [
        entry("latest", files, days=30),
        entry("autobuild-2026-11-30-12-45", files, days=4),
        entry("autobuild-2026-11-29-12-45", ffmpeg_files(), days=5),
    ]
    release = catalog.required(FFMPEG_DISTRIBUTION)
    assert release.version == "n10.0-7-gb19b76de55"
    assert release.tag == "autobuild-2026-11-30-12-45"
    assert release.file == "ffmpeg-n10.0-7-gb19b76de55-win64-gpl-shared-10.0.zip"
    assert release.title == "FFmpeg 10.0 (2026-11-30)"


def test_latest_build_of_the_same_ffmpeg_version_wins() -> None:
    now = datetime.now(UTC)
    builds = [
        Release("stable", f"n9.1-{n}-gaaaaaaaaaa", FFMPEG_DISTRIBUTION, "", now - timedelta(days=d))
        for n, d in ((7, 5), (9, 4), (12, 1))
    ]
    assert newest(builds, now, WAITING_PERIOD) == builds[1]


@pytest.mark.parametrize(
    "version,number",
    [
        ("n9.1-7-gb19b76de55", (9, 1)),
        ("n9.1.1", (9, 1, 1)),
        ("2026.12.18.232715", (2026, 12, 18, 232715)),
        ("N-129410-g7deb6639f9", ()),
    ],
)
def test_version_numbers(version: str, number: tuple[int, ...]) -> None:
    assert version_number(version) == number


@pytest.mark.parametrize("releases", [{}, "text", [1], [{}], [{"draft": False}]])
def test_unrecognized_data_is_a_failure(
    catalog: ReleaseCatalog, github: FakeGitHub, releases: object
) -> None:
    github.releases = releases
    with pytest.raises(ManagedError, match="unrecognized"):
        catalog.eligible(YT_DLP_DISTRIBUTION, "stable")
    assert not catalog.cache_path.exists()


def test_oversized_answer_is_rejected(
    catalog: ReleaseCatalog, github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tool_releases, "QUERY_LIMIT_BYTES", 10)
    github.releases = [entry("2026.12.12", YT_DLP_FILES)]
    with pytest.raises(ManagedError, match="larger than expected"):
        catalog.eligible(YT_DLP_DISTRIBUTION, "stable")


# Cache


def test_recent_answer_is_reused_and_expires_after_six_hours(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    files = ffmpeg_files("n9.1-7-gb19b76de55")
    github.releases = [entry("autobuild-2026-11-30-12-45", files)]
    first = catalog.required(FFMPEG_DISTRIBUTION)
    again = catalog.required(FFMPEG_DISTRIBUTION)
    assert again == first and again.size == first.size and again.published == first.published
    assert len(github.requests) == 1
    # Another tool has its own answer, and does not discard this one.
    github.releases = [entry("v2.9.10", [DENO_FILE, DENO_FILE + ".sha256sum"])]
    assert catalog.required(DENO_DISTRIBUTION).version == "2.9.10"
    catalog.required(FFMPEG_DISTRIBUTION)
    assert len(github.requests) == 2
    data = json.loads(catalog.cache_path.read_text(encoding="utf-8"))
    data["deno/stable"]["time"] = time.time() - 6 * 60 * 60 - 1
    catalog.cache_path.write_text(json.dumps(data), encoding="utf-8")
    catalog.required(DENO_DISTRIBUTION)
    assert len(github.requests) == 3


DENO_FILE = "deno-x86_64-pc-windows-msvc.zip"
DATE = "2026-01-01T00:00:00+00:00"


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        "{}",
        '{"yt-dlp/stable": null}',
        json.dumps({"yt-dlp/stable": {"time": time.time(), "releases": [["../x", "", DATE, 1]]}}),
        json.dumps(
            {"yt-dlp/stable": {"time": time.time(), "releases": [["2026.01.01", "../x", DATE, 1]]}}
        ),
    ],
)
def test_invalid_cache_is_ignored(
    catalog: ReleaseCatalog, github: FakeGitHub, content: str
) -> None:
    catalog.cache_path.write_text(content, encoding="utf-8")
    github.releases = [entry("2026.12.12", YT_DLP_FILES)]
    assert catalog.required(YT_DLP_DISTRIBUTION).version == "2026.12.12"
    assert len(github.requests) == 1


# Updates of the tools in use


def test_newer_release_is_reported_without_downloading_it(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    github.releases = [entry("2026.12.12", YT_DLP_FILES)]
    (status,) = find_releases([in_use("2026.11.30")], catalog)
    assert status.update == "available" and status.available_version == "2026.12.12"
    (update,) = pending_updates([status], None)
    assert update.installed == "2026.11.30"
    assert update.release is not None and update.release.version == "2026.12.12"
    assert not any("/download/" in path for path in github.requests)


@pytest.mark.parametrize("version", ["2026.12.12", "2026.12.20"])
def test_same_or_forced_newer_version_is_current(
    catalog: ReleaseCatalog, github: FakeGitHub, version: str
) -> None:
    github.releases = [entry("2026.12.12", YT_DLP_FILES)]
    (status,) = find_releases([in_use(version)], catalog)
    assert status.update == "current" and pending_updates([status], None) == []


@pytest.mark.parametrize(
    "available,update", [("n9.1-99-gcccccccccc", "current"), ("n9.1.1-1-gcccccccccc", "available")]
)
def test_ffmpeg_is_announced_only_with_a_higher_number(
    catalog: ReleaseCatalog, github: FakeGitHub, available: str, update: str
) -> None:
    github.releases = [entry("autobuild-2026-11-30-12-45", ffmpeg_files(available))]
    tools = [in_use("n9.1-7-gb19b76de55", spec) for spec in SPECS[1:3]]
    found = find_releases(tools, catalog)
    assert [status.update for status in found] == [update, update]
    # Both programs are one update and one question to GitHub.
    assert len(pending_updates(found, None)) == (update == "available")
    assert len(github.requests) == 1


def test_failed_discovery_is_unknown_and_keeps_the_tool_usable(
    catalog: ReleaseCatalog, github: FakeGitHub
) -> None:
    github.status = 403
    (status,) = find_releases([in_use("2026.11.30")], catalog)
    assert status.update == "unknown" and status.usable
    assert "HTTP 403" in status.update_message


def test_copies_of_the_user_are_not_queried() -> None:
    client = Mock(spec=ReleaseClient)
    tools = [ToolStatus(spec, "/tool", "1.0") for spec in SPECS]
    found = find_releases(tools, ReleaseCatalog(client))
    client.releases.assert_not_called()
    assert {status.update_message for status in found} == {"Not managed by this app"}
    assert all(status.update == "unknown" for status in found)


def test_old_winget_error_of_a_copy_that_is_not_managed_is_forgotten(tmp_path: Path) -> None:
    errors = UpdateErrors(tmp_path / "errors.json")
    errors.store(YT_DLP.package, "Installer hash does not match", Mock())
    tools = [ToolStatus(YT_DLP, "/tool", "2026.10.26")]
    errors.forget_solved(find_releases(tools, ReleaseCatalog(Mock(spec=ReleaseClient))))
    assert errors.load() == ()
