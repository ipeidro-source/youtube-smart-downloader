"""Join the packages that CI built on each system into the files of one release.

It only uses the standard library, and the files are the ones that each system tested.
"""

import argparse
import hashlib
import json
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import Any

CHECKSUMS = "SHA256SUMS.txt"
PROVENANCE = "PROVENANCE.json"
SYSTEMS = ("windows", "linux", "macos")
SAME_ORIGIN = ("version", "commit", "repository", "run_id")


def sha256(path: Path) -> str:
    """Return the checksum of a file."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_description(folder: Path, files: Iterable[str], provenance: dict[str, Any]) -> None:
    """Write PROVENANCE.json, and SHA256SUMS.txt for it and the files."""
    # LF endings on Windows too: sha256sum rejects CRLF.
    text = json.dumps(provenance, indent=2) + "\n"
    (folder / PROVENANCE).write_text(text, encoding="utf-8", newline="\n")
    lines = [f"{sha256(folder / name)}  {name}\n" for name in (*files, PROVENANCE)]
    (folder / CHECKSUMS).write_text("".join(lines), encoding="utf-8", newline="\n")


def _check_files(folder: Path, system: str) -> list[str]:
    """Return the names of the files of a system, if they are exactly the ones that it tested."""
    lines = (folder / CHECKSUMS).read_text(encoding="utf-8").splitlines()
    listed = {name: digest for digest, name in (line.split("  ") for line in lines)}
    if {path.name for path in folder.iterdir()} != {*listed, CHECKSUMS}:
        raise ValueError(f"The files of {system} are not the ones of its {CHECKSUMS}")
    for name, digest in listed.items():
        if sha256(folder / name) != digest:
            raise ValueError(f"Wrong checksum of {name} of {system}")
    return [name for name in listed if name != PROVENANCE]


def combine(parts: Path, target: Path) -> None:
    """Check the folder of each system, with any name, and create the one of the release.

    Raises:
        ValueError: A system is missing or repeated, or its files were changed or come from another
            origin.
    """
    found: dict[str, tuple[Path, dict[str, Any]]] = {}
    for folder in sorted(parts.iterdir()):
        provenance = json.loads((folder / PROVENANCE).read_text(encoding="utf-8"))
        (system,) = provenance["systems"]
        if system in found:
            raise ValueError(f"There are two packages of {system}")
        found[system] = (folder, provenance)
    if set(found) != set(SYSTEMS):
        raise ValueError(f"There are only packages of {sorted(found)}")
    # The main fields are the ones of Windows, as when there were no more systems.
    combined = {**found["windows"][1], "systems": {}}
    target.mkdir()
    names = []
    for system in SYSTEMS:
        folder, provenance = found[system]
        for key in SAME_ORIGIN:
            if provenance[key] != combined[key]:
                raise ValueError(f"The package of {system} has another {key}")
        for name in _check_files(folder, system):
            shutil.copyfile(folder / name, target / name)
            names.append(name)
        combined["systems"] |= provenance["systems"]
    write_description(target, names, combined)


def main() -> None:
    """Join the packages of the three systems."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parts", type=Path, help="folder with one folder for each system")
    parser.add_argument("target", type=Path, help="new folder for the files of the release")
    args = parser.parse_args()
    combine(args.parts, args.target)
    print((args.target / CHECKSUMS).read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
