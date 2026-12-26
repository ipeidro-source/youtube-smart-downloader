"""Conservative CI planning and final result evaluation (standard library only)."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

GENERAL_DOCS = frozenset(
    {
        "README.md",
        "AGENTS.md",
        "CLAUDE.md",
        "SECURITY.md",
        "docs/architecture.md",
        "docs/development.md",
        "docs/status.md",
    }
)

OPENSPEC_CONTRACT_FILES = frozenset(
    {
        "openspec/config.yaml",
        "openspec/schemas/platform-minimal/schema.yaml",
        "openspec/schemas/platform-minimal/templates/proposal.md",
        "openspec/schemas/platform-minimal/templates/specs/spec.md",
    }
)
OPENSPEC_DOCUMENT = re.compile(
    r"openspec/(?:specs/[^/]+/spec\.md|changes/(?:archive/)?[^/]+/"
    r"(?:proposal\.md|design\.md|tasks\.md|\.openspec\.yaml|specs/[^/]+/spec\.md))"
)


def classify(paths: list[str], *, force_full: bool = False) -> dict[str, str]:
    """Decide which validations the changed paths require. No paths means full validation."""
    full = force_full or not paths
    openspec = full
    for path in paths:
        if path.startswith("openspec/"):
            openspec = True
            if path not in OPENSPEC_CONTRACT_FILES and not OPENSPEC_DOCUMENT.fullmatch(path):
                full = True
        elif path not in GENERAL_DOCS:
            full = True
    return {"full": str(full).lower(), "openspec": str(openspec or full).lower()}


def git(*args: str) -> bytes:
    """Run Git and return its raw output."""
    return subprocess.check_output(["git", *args], stderr=subprocess.PIPE)


def changed_paths(event: dict[str, Any], event_name: str) -> list[str]:
    """Use complete local history; no API pagination or rename/path quoting ambiguity."""
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Incomplete Git history")
    if event_name == "pull_request":
        base = event["pull_request"]["base"]["sha"]
        head = event["pull_request"]["head"]["sha"]
    elif event_name == "push":
        base, head = event["before"], event["after"]
    else:
        raise ValueError("Unclassified event")
    for revision in (base, head):
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
            raise ValueError("Invalid revision")
        git("cat-file", "-e", f"{revision}^{{commit}}")
    if event_name == "pull_request":
        base = git("merge-base", base, head).decode("ascii").strip()
    # --no-renames represents a rename as deletion + addition, checking both names.
    raw = git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", base, head, "--")
    return [path.decode("utf-8", errors="strict") for path in raw.split(b"\0") if path]


def plan(event: dict[str, Any], event_name: str, reusable: bool) -> dict[str, str]:
    """Return the validation plan of an event, or full validation if it is uncertain."""
    if (
        reusable
        or event_name not in {"pull_request", "push"}
        or event.get("ref", "").startswith("refs/tags/")
    ):
        return classify([], force_full=True)
    try:
        return classify(changed_paths(event, event_name))
    except (KeyError, ValueError, UnicodeError, subprocess.SubprocessError) as error:
        print(f"Change detection unavailable ({type(error).__name__}); requiring full CI.")
        return classify([], force_full=True)


def evaluate(needs: dict[str, Any]) -> list[str]:
    """Return the reasons why the job results do not satisfy the plan."""
    errors = []
    detection = needs.get("changes", {})
    if detection.get("result") != "success":
        errors.append("Change detection job did not succeed")
    outputs = detection.get("outputs", {})
    for flag in ("full", "openspec"):
        if outputs.get(flag) not in {"true", "false"}:
            errors.append(f"Missing or invalid plan: {flag}")
    if outputs.get("full") == "true" and outputs.get("openspec") != "true":
        errors.append("Full validation must include OpenSpec")
    if needs.get("workflows", {}).get("result") != "success":
        errors.append("Workflow validation did not succeed")
    for job, flag in (("test", "full"), ("windows-executable", "full"), ("openspec", "openspec")):
        required = outputs.get(flag) != "false" or detection.get("result") != "success"
        result = needs.get(job, {}).get("result")
        allowed = {"success"} if required else {"success", "skipped"}
        if result not in allowed:
            errors.append(f"{job}: {result!r}; required={required}")
    return errors


def main() -> None:
    """Write the plan as job outputs, or exit with an error if the results break it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "result"))
    args = parser.parse_args()
    if args.command == "result":
        errors = evaluate(json.loads(os.environ["CI_NEEDS"]))
        if errors:
            raise SystemExit("\n".join(errors))
        print("All required validations succeeded; skips match the plan.")
    else:
        try:
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
            outputs = plan(
                event, os.environ["GITHUB_EVENT_NAME"], os.environ.get("CI_REUSABLE") == "true"
            )
        except (OSError, KeyError, ValueError):
            print("Cannot read event; requiring full CI.")
            outputs = classify([], force_full=True)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
            for key, value in outputs.items():
                stream.write(f"{key}={value}\n")
        print(json.dumps(outputs))


if __name__ == "__main__":
    main()
