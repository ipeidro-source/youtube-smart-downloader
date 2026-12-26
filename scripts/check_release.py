"""Reject releases that do not come from a tag matching the project version."""

import os
import tomllib
from pathlib import Path


def main() -> None:
    """Exit with an error unless the run is on the tag of the project version."""
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_REF_TYPE") != "tag":
        raise SystemExit("The release workflow must run on a tag")
    if tag != "v" + version:
        raise SystemExit(f"Tag {tag!r} must match the project version v{version}")
    print(f"OK: tag {tag} matches the project version.")


if __name__ == "__main__":
    main()
