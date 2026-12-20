"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def private_local_folder(monkeypatch, tmp_path_factory):
    """Keep every test away from the yt-dlp source chosen by the real user."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("localappdata")))
