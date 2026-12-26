"""Reject tags that do not match the project version."""

import os
import tomllib
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if tag != "v" + version:
        raise SystemExit(f"Tag {tag!r} must match the project version v{version}")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as stream:
            stream.write(f"version={version}\n")


if __name__ == "__main__":
    main()
