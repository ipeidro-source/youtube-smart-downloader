"""Check that the notices of a package are the ones of what it includes."""

import json
import sys
from importlib.metadata import PathDistribution, distribution
from pathlib import Path

import pytest
import third_party
from third_party import Entry, included, is_system_library, library_licenses, write_notices

from youtube_smart_downloader import platforms
from youtube_smart_downloader.platforms import System

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path(sys.base_prefix)


def python_entry(name: str) -> Entry:
    return name, str(PYTHON / name), "BINARY"


@pytest.mark.parametrize(
    "system, name, expected",
    [
        ("windows", "python312.dll", {"zlib"}),
        ("windows", "libcrypto-3-x64.dll", {"OpenSSL"}),
        ("windows", "tcl86t.dll", {"Tcl", "zlib"}),
        ("windows", "tk86t.dll", {"Tk"}),
        ("windows", "VCRUNTIME140_1.dll", set()),
        ("windows", "_uuid.pyd", set()),
        ("linux", "python3.12/lib-dynload/_uuid.cpython-312-x86_64-linux-gnu.so", {"libuuid"}),
        ("linux", "libpython3.12.so.1.0", {"OpenSSL"}),
        ("linux", "libtcl9.0.so", {"Tcl", "zlib"}),
        ("macos", "libpython3.12.dylib", {"OpenSSL"}),
        ("macos", "libtcl9tk9.0.dylib", {"Tk"}),
        ("macos", "_socket.cpython-312-darwin.so", set()),
    ],
)
def test_licenses_of_the_libraries(system: System, name: str, expected: set[str]) -> None:
    assert library_licenses(name, system) == expected


def test_only_linux_includes_the_libraries_of_its_screen() -> None:
    licenses = library_licenses("libtcl9tk9.0.so", "linux")
    assert {"Tk", "libX11", "libxcb", "Fontconfig", "FreeType"} <= licenses
    assert "Tcl" not in licenses


def test_an_unknown_library_stops_the_build() -> None:
    with pytest.raises(RuntimeError, match="Unknown library.*libnew"):
        library_licenses("libnew.so.1", "linux")


def test_every_library_that_is_used_has_its_text() -> None:
    names = ("libtcl9tk9.0.so", "libtcl9.0.so", "libpython3.12.so", "_uuid.so", "_ctypes.so")
    for name in (*names, "_bz2.so", "_decimal.so", "_lzma.so", "pyexpat.so", "zlib.so"):
        for license_name in library_licenses(name, "linux"):
            assert (ROOT / f"licenses/{license_name}-LICENSE.txt").stat().st_size


def test_only_libraries_of_the_computer_are_left_out() -> None:
    assert is_system_library(("libz.so.1", "/lib/x86_64-linux-gnu/libz.so.1", "BINARY"))
    assert not is_system_library(("libz.so.1", "/home/user/libz.so.1", "BINARY"))
    assert not is_system_library(("libnew.so.1", "/usr/lib/libnew.so.1", "BINARY"))


def test_packages_are_the_ones_of_the_included_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "linux")
    package = distribution("customtkinter")
    font = next(x for x in package.files or [] if x.name.startswith("Roboto"))
    entries = [
        ("customtkinter/font", str(font.locate()), "DATA"),
        ("youtube_smart_downloader", str(ROOT / "src/youtube_smart_downloader/core.py"), "DATA"),
        ("json", str(PYTHON / "lib/json.py"), "PYMODULE"),
        ("link.so", "pillow.libs/link.so", "SYMLINK"),
        python_entry("_bz2.so"),
    ]
    packages, licenses = included(entries, ROOT)
    assert packages == {"customtkinter", "pyinstaller"}
    assert licenses == {"CPython", "Roboto", "bzip2"}


def test_a_file_of_unknown_origin_stops_the_build(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Unknown origin.*stray.txt"):
        included([("stray.txt", str(tmp_path / "stray.txt"), "DATA")], ROOT)


def test_notices_have_each_component_and_its_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(platforms, "system", lambda: "macos")
    write_notices([python_entry("_bz2.so")], ROOT, tmp_path)
    notices = (tmp_path / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    for title in ("bzip2", "CPython", f"Python {sys.version.split()[0]}"):
        assert f"- {title}\n" in notices and f"\n{title}\n{'=' * 72}\n" in notices
    assert "Julian" in notices and "Bootloader" in notices
    assert "libX11" not in notices
    components = json.loads((tmp_path / "THIRD_PARTY_COMPONENTS.json").read_text("utf-8"))
    assert components["libraries"] == ["bzip2"]
    assert [x["name"] for x in components["build_inputs"]] == ["pyinstaller", "Python"]


@pytest.mark.parametrize("library", ["_dbm.so", "_sqlite3.so"])
def test_a_library_without_its_license_stops_the_build(tmp_path: Path, library: str) -> None:
    with pytest.raises(RuntimeError, match="No license text found"):
        write_notices([python_entry(library)], ROOT, tmp_path)


def test_a_package_without_its_license_stops_the_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(third_party, "included", lambda *arguments: ({"pyinstaller"}, set()))
    monkeypatch.setattr(PathDistribution, "files", [])
    with pytest.raises(RuntimeError, match="No installed license text found for pyinstaller"):
        write_notices([], ROOT, tmp_path)
