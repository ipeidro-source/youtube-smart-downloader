"""Find which components a package really includes, and collect the text of their licenses.

The entries are the ones of PyInstaller: destination, source and kind of each file. An unknown
library stops the build, so that no component is published without its notices.
"""

import json
import re
import sys
from collections.abc import Iterable
from importlib.metadata import Distribution, distribution, distributions
from pathlib import Path

from youtube_smart_downloader import platforms
from youtube_smart_downloader.platforms import System

Entry = tuple[str, str, str]

PROJECT = "youtube-smart-downloader"
PACKAGER = "pyinstaller"
"""Its bootloader starts every package, but it is not one of the entries."""

SYSTEM_LIBRARIES = frozenset({"libgcc_s.so.1", "libobjc.so.4", "libstdc++.so.6", "libz.so.1"})
"""Libraries of the Linux computer that builds. Every desktop has the ones that are needed."""

# Libraries of Python and the files of licenses/ that they need, from the metadata that
# python-build-standalone publishes for each system. Without its text, such as the one of Berkeley
# DB for _dbm, a library cannot be included.
_LIBRARIES = {
    r"_bz2": ("bzip2",),
    r"_ctypes|libffi": ("libffi",),
    r"_curses": ("ncurses",),
    r"_dbm": ("Berkeley-DB",),
    r"_decimal": ("mpdecimal",),
    r"_lzma": ("XZ",),
    r"_sqlite3|sqlite3": ("SQLite",),
    r"libcrypto|libssl": ("OpenSSL",),
    r"pyexpat": ("Expat",),
    r"readline": ("libedit", "ncurses"),
    r"(lib)?tcl(?!9tk)": ("Tcl", "zlib"),
    r"(lib)?(tcl9)?tk\d": ("Tk",),
    r"zlib": ("zlib",),
    # The license of Python for Windows includes the terms of these ones.
    r"vcruntime|msvcp|ucrtbase|api-ms-win": (),
}
_LIBRARIES_OF_SYSTEM: dict[System, dict[str, tuple[str, ...]]] = {
    "windows": {r"python3": ("zlib",)},
    "linux": {
        r"libpython3": ("OpenSSL",),
        r"_uuid": ("libuuid",),
        r"binascii": ("zlib",),
        r"libtcl9tk": (
            *("Expat", "Fontconfig", "FreeType", "libX11", "libXau", "libXft", "libXrender"),
            *("libxcb", "zlib"),
        ),
    },
    "macos": {r"libpython3": ("OpenSSL",), r"_uuid": ("libuuid",)},
}


def is_system_library(entry: Entry) -> bool:
    """Tell whether an entry is a library that the package takes from the computer of the user."""
    name, source, _ = entry
    return name in SYSTEM_LIBRARIES and source.startswith(("/lib/", "/usr/lib/"))


def library_licenses(name: str, system: System) -> set[str]:
    """Return the licenses, besides the one of Python, of a library included with it.

    Raises:
        RuntimeError: The library is unknown.
    """
    name = name.rpartition("/")[2]
    rules = (*_LIBRARIES.items(), *_LIBRARIES_OF_SYSTEM[system].items())
    found = [licenses for pattern, licenses in rules if re.match(pattern, name, re.I)]
    if not found and name.split(".")[0] not in sys.stdlib_module_names:
        raise RuntimeError(f"Unknown library, whose license has to be reviewed: {name}")
    return {license_name for licenses in found for license_name in licenses}


def _package_files() -> dict[Path, str]:
    """Return the package of each installed file."""
    return {
        folder / item: package.name
        for package in distributions()
        for folder in [Path(str(package.locate_file(""))).resolve()]
        for item in package.files or []
    }


def included(entries: Iterable[Entry], root: Path) -> tuple[set[str], set[str]]:
    """Return the packages and the files of licenses/ of a list of entries.

    Raises:
        RuntimeError: There is a file of unknown origin.
    """
    files = _package_files()
    python = Path(sys.base_prefix).resolve()
    packages, licenses = {PACKAGER}, {"CPython"}
    for name, location, kind in entries:
        source = Path(location)
        # The links and options point to other entries, and a namespace has no file.
        if not source.is_absolute():
            continue
        source = source.resolve()
        name = name.replace("\\", "/")
        if source in files:
            packages.add(files[source])
            if "Roboto" in source.name:
                licenses.add("Roboto")
        elif kind in {"BINARY", "EXTENSION"}:
            licenses |= library_licenses(name, platforms.system())
        elif not source.is_relative_to(python) and not source.is_relative_to(root):
            raise RuntimeError(f"Unknown origin of an included file: {name}")
    return packages - {PROJECT}, licenses


def _license_texts(package: Distribution) -> list[tuple[str, str]]:
    files = [
        item
        for item in package.files or []
        if ".dist-info/" in item.as_posix()
        and item.name.lower().startswith(("license", "copying", "notice"))
    ]
    if not files:
        raise RuntimeError(f"No installed license text found for {package.name}")
    return [
        (f"{package.name} {package.version} / {item.name}", item.read_text(encoding="utf-8"))
        for item in sorted(files)
    ]


def _python_license() -> tuple[str, str]:
    version = sys.version.split()[0]
    folders = (Path(sys.base_prefix), Path(json.__file__).parents[1])
    for path in (folder / "LICENSE.txt" for folder in folders):
        if path.is_file():
            return f"Python {version}", path.read_text(encoding="utf-8")
    raise RuntimeError("The Python installation must include LICENSE.txt")


def write_notices(entries: Iterable[Entry], root: Path, target: Path) -> None:
    """Write the notices and the list of the components of a package, without network access."""
    packages, licenses = included(entries, root)
    used = [distribution(name) for name in sorted(packages, key=str.lower)]
    sections = [_python_license()]
    for package in used:
        sections += _license_texts(package)
    for name in sorted(licenses, key=str.lower):
        path = root / f"licenses/{name}-LICENSE.txt"
        if not path.is_file():
            raise RuntimeError(f"No license text found for {name}")
        sections.append((name, path.read_text(encoding="utf-8")))
    titles = "\n".join(f"- {title}" for title, _ in sections)
    sections.insert(0, ("Components of this package and their licenses", titles))
    (target / "THIRD_PARTY_NOTICES.txt").write_text(
        "\n\n".join(f"{'=' * 72}\n{title}\n{'=' * 72}\n{text}" for title, text in sections),
        encoding="utf-8",
    )
    components = {
        "build_inputs": [
            *({"name": package.name, "version": package.version} for package in used),
            {"name": "Python", "version": sys.version.split()[0]},
        ],
        "libraries": sorted(licenses - {"CPython"}, key=str.lower),
    }
    (target / "THIRD_PARTY_COMPONENTS.json").write_text(
        json.dumps(components, indent=2) + "\n", encoding="utf-8"
    )
