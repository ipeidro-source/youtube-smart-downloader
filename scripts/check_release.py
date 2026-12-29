"""Reject releases of a wrong version or commit, or of a version that is already published."""

import os
import subprocess
import tomllib
from pathlib import Path


def check_source(version: str) -> None:
    """Require the tag of the version or a manual run on main, and the version entered."""
    tag = f"v{version}"
    ref = os.environ.get("GITHUB_REF", "")
    if ref not in ("refs/heads/main", f"refs/tags/{tag}"):
        raise SystemExit(f"The release must run on main or on the tag {tag}, not on {ref!r}")
    requested = os.environ.get("RELEASE_VERSION", "")
    # Only a pushed tag has no version entered by the owner.
    if os.environ.get("GITHUB_EVENT_NAME") != "push" and requested != version:
        raise SystemExit(f"The version entered, {requested!r}, is not the project one, {version}")


def published_tags() -> list[str]:
    """Return the tags of the published releases. A failed attempt can leave a draft."""
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100"
    query = ".[] | select(.draft | not) | .tag_name"
    command = ["gh", "api", "--paginate", path, "--jq", query]
    return subprocess.check_output(command, text=True, encoding="utf-8").splitlines()


def tagged_commit(tag: str) -> str | None:
    """Return the commit of a tag in the remote repository, or nothing if it does not exist."""
    ref = f"refs/tags/{tag}"
    # An annotated tag also lists its commit, with the suffix ^{}.
    command = ["git", "ls-remote", "origin", ref, ref + "^{}"]
    lines = subprocess.check_output(command, text=True, encoding="utf-8").splitlines()
    commits = {name: commit for commit, name in (line.split("\t") for line in lines)}
    return commits.get(ref + "^{}", commits.get(ref))


def main() -> None:
    """Check the run and give the tag to the workflow."""
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    tag = f"v{version}"
    check_source(version)
    commit = os.environ["GITHUB_SHA"]
    if tag in published_tags():
        raise SystemExit(f"The release {tag} already exists: create a new version")
    tagged = tagged_commit(tag)
    if tagged is None and os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit(f"The tag {tag} was deleted")
    # On the same commit, it is a pushed tag or the recovery of a failed release.
    if tagged not in (None, commit):
        raise SystemExit(f"The tag {tag} already exists on another commit")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        output.write(f"tag={tag}\n")
    print(f"OK: {tag} can be published from {commit}.")


if __name__ == "__main__":
    main()
