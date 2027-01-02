"""Shared fixtures."""

import ctypes
import os
import shutil
import subprocess
import sys
import tkinter
from collections.abc import Iterator
from pathlib import Path

import pytest

from youtube_smart_downloader import platforms

_virtual_screen: "subprocess.Popen[bytes] | None" = None


def pytest_configure() -> None:
    """Give the GUI tests a virtual screen on a Linux computer without one, such as in CI."""
    global _virtual_screen
    if not sys.platform.startswith("linux") or os.environ.get("DISPLAY"):
        return
    if not shutil.which("Xvfb"):
        return
    reader, writer = os.pipe()
    command = ["Xvfb", "-displayfd", str(writer), "-screen", "0", "1280x1024x24"]
    _virtual_screen = subprocess.Popen(command, pass_fds=[writer], stderr=subprocess.DEVNULL)
    os.close(writer)
    with os.fdopen(reader) as stream:
        number = stream.readline().strip()  # Empty if it ends without starting.
    if number:
        os.environ["DISPLAY"] = f":{number}"


def pytest_unconfigure() -> None:
    """Stop the virtual screen."""
    if _virtual_screen is not None:
        _virtual_screen.terminate()
        _virtual_screen.wait()


@pytest.fixture(scope="session")
def tcl_output() -> Iterator[None]:
    """Give Tcl its own standard handles on Windows, which are open until the end.

    Tcl keeps the ones that the process has when it starts. pytest closes and replaces those in
    each test to capture the output, and Windows gives the number of a closed one to another file.
    When it is a file that Tcl opens, Tcl believes that it is already open and fails: now and then
    it "can't find a usable init.tcl", or cannot read an image. The application does not replace
    its output, so it is not affected.
    """
    if sys.platform != "win32":
        yield
        return
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    kernel32.SetStdHandle.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    with (
        open(os.devnull, "rb") as stdin,
        open(os.devnull, "wb") as out,
        open(os.devnull, "wb") as err,
    ):
        # The numbers of Windows for the input, the output and the errors.
        own = {2**32 - 10: stdin, 2**32 - 11: out, 2**32 - 12: err}
        previous = {number: kernel32.GetStdHandle(number) for number in own}
        try:
            for number, file in own.items():
                kernel32.SetStdHandle(number, msvcrt.get_osfhandle(file.fileno()))
            interpreter = tkinter.Tcl()
        finally:
            for number, handle in previous.items():
                kernel32.SetStdHandle(number, handle)
        yield
        del interpreter


@pytest.fixture
def screen(tcl_output: None) -> None:
    """Skip a GUI test without a screen. In CI that is a failure: the three systems have one."""
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        if os.environ.get("CI"):
            pytest.fail("The GUI tests need Xvfb")
        pytest.skip("It needs a display or Xvfb")


@pytest.fixture(autouse=True)
def private_user_folders(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Keep every test away from the preferences and the tools chosen by the real user."""
    folder = tmp_path_factory.mktemp("user")
    if sys.platform != "win32":
        # Programs look for the permission to use the screen in the real folder.
        authority = os.environ.get("XAUTHORITY", str(Path.home() / ".Xauthority"))
        monkeypatch.setenv("XAUTHORITY", authority)
        monkeypatch.setenv("HOME", str(folder))
    for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APPDATA", str(folder / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(folder / "local"))


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the folders, names, texts and origins of Windows on any system."""
    monkeypatch.setattr(platforms, "system", lambda: "windows")


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send external requests of the tools to a closed local port; loopback still works."""
    for name in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
        monkeypatch.setenv(name.upper(), "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.setenv(name, "127.0.0.1,localhost")
