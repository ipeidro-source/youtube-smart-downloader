"""CI policy regressions runnable with unittest alone and with the existing pytest suite."""

import hashlib
import json
import os
import re
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
POLICY = runpy.run_path(str(ROOT / "scripts/ci_policy.py"))
VALIDATION = runpy.run_path(str(ROOT / "scripts/validate_openspec.py"))


def needs(full: str = "false", openspec: str = "false") -> dict[str, Any]:
    return {
        "changes": {"result": "success", "outputs": {"full": full, "openspec": openspec}},
        "workflows": {"result": "success"},
        "test": {"result": "success" if full == "true" else "skipped"},
        "windows-executable": {"result": "success" if full == "true" else "skipped"},
        "openspec": {"result": "success" if openspec == "true" else "skipped"},
    }


class ClassificationTests(unittest.TestCase):
    def test_change_classes(self) -> None:
        cases = [
            (["README.md"], False, False),
            (["AGENTS.md", "docs/status.md"], False, False),
            (["CLAUDE.md", "SECURITY.md", "docs/development.md"], False, False),
            (["docs/project-status.md"], True, True),
            (["openspec/specs/audio-selection/spec.md"], False, True),
            (["openspec/changes/example/proposal.md"], False, True),
            (["openspec/schemas/platform-minimal/schema.yaml"], False, True),
            (["openspec/config.yaml"], False, True),
            (["openspec/schemas/platform-minimal/templates/proposal.md"], False, True),
            (["docs/PRIVACY.md"], True, True),
            (["docs/THIRD_PARTY.md"], True, True),
            (["docs/UNINSTALL.md"], True, True),
            (["PRIVACY.md"], True, True),
            (["LICENSE"], True, True),
            (["src/youtube_smart_downloader/app.py"], True, True),
            (["tests/test_app.py"], True, True),
            (["scripts/build_windows.py"], True, True),
            (["uv.lock"], True, True),
            ([".github/workflows/ci.yml"], True, True),
            (["new-doc.md"], True, True),
            (["openspec/unknown.py"], True, True),
            (["openspec/specs/example/unknown.md"], True, True),
            (["openspec/changes/example/design.md"], False, True),
            (["openspec/changes/example/tasks.md"], False, True),
            (["openspec/changes/example/.openspec.yaml"], False, True),
            (["openspec/changes/example/specs/example/spec.md"], False, True),
            (["openspec/changes/archive/2026-01-01-example/proposal.md"], False, True),
            (["README.md", "openspec/specs/example/spec.md"], False, True),
            (["openspec/specs/example/spec.md", "src/example.py"], True, True),
            ([], True, True),
        ]
        for paths, full, openspec in cases:
            with self.subTest(paths=paths):
                self.assertEqual(
                    POLICY["classify"](paths),
                    {"full": str(full).lower(), "openspec": str(openspec).lower()},
                )

    def test_forced_events_and_reusable_calls(self) -> None:
        for event, name, reusable in [
            ({}, "workflow_dispatch", False),
            ({"ref": "refs/tags/v1.0"}, "push", False),
            ({}, "release", False),
            ({}, "pull_request", True),
            ({}, "push", True),
        ]:
            with self.subTest(name=name, reusable=reusable):
                self.assertEqual(
                    POLICY["plan"](event, name, reusable), {"full": "true", "openspec": "true"}
                )

    def test_detection_errors_require_full_ci(self) -> None:
        for error in (
            ValueError("shallow"),
            KeyError("before"),
            subprocess.CalledProcessError(1, "git"),
        ):
            with (
                self.subTest(error=error),
                patch.dict(
                    POLICY["plan"].__globals__, changed_paths=unittest.mock.Mock(side_effect=error)
                ),
            ):
                self.assertEqual(
                    POLICY["plan"]({}, "push", False), {"full": "true", "openspec": "true"}
                )


class ResultTests(unittest.TestCase):
    def test_documentation_openspec_and_full_success(self) -> None:
        for full, openspec in (("false", "false"), ("false", "true"), ("true", "true")):
            self.assertEqual(POLICY["evaluate"](needs(full, openspec)), [])

    def test_required_jobs_cannot_fail_cancel_skip_or_disappear(self) -> None:
        for job in ("changes", "test", "windows-executable", "openspec"):
            for result in ("failure", "cancelled", "skipped", None, "timed_out"):
                with self.subTest(job=job, result=result):
                    state = needs("true", "true")
                    state[job]["result"] = result
                    self.assertTrue(POLICY["evaluate"](state))

    def test_workflow_validation_is_always_required(self) -> None:
        for full in ("false", "true"):
            for result in ("failure", "cancelled", "skipped", None):
                with self.subTest(full=full, result=result):
                    state = needs(full, "true")
                    state["workflows"]["result"] = result
                    self.assertTrue(POLICY["evaluate"](state))

    def test_optional_job_failure_is_not_hidden(self) -> None:
        for job in ("test", "windows-executable", "openspec"):
            for result in ("failure", "cancelled", None):
                state = needs()
                state[job]["result"] = result
                self.assertTrue(POLICY["evaluate"](state))

    def test_invalid_or_inconsistent_plan_is_rejected(self) -> None:
        for outputs in (
            {},
            {"full": "true", "openspec": "false"},
            {"full": "", "openspec": "true"},
        ):
            state = needs()
            state["changes"]["outputs"] = outputs
            self.assertTrue(POLICY["evaluate"](state))
        state = needs("true", "true")
        del state["windows-executable"]
        self.assertTrue(POLICY["evaluate"](state))


class GitDetectionTests(unittest.TestCase):
    def test_real_git_add_modify_delete_rename_and_missing_history(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args: str) -> bytes:
                return subprocess.check_output(
                    ["git", "-C", directory, *args], stderr=subprocess.PIPE
                )

            git("init", "-b", "main")
            git("config", "user.name", "CI test")
            git("config", "user.email", "ci@example.invalid")
            (root / "README.md").write_text("baseline")
            (root / "runtime.txt").write_text("runtime resource")
            git("add", ".")
            git("commit", "-m", "baseline")
            base = git("rev-parse", "HEAD").decode().strip()
            (root / "README.md").write_text("changed")
            git("add", ".")
            git("commit", "-m", "documentation")
            head = git("rev-parse", "HEAD").decode().strip()
            with patch.dict(POLICY["changed_paths"].__globals__, git=git):
                paths = POLICY["changed_paths"]({"before": base, "after": head}, "push")
                self.assertEqual(paths, ["README.md"])
                (root / "docs").mkdir(exist_ok=True)
                git("mv", "runtime.txt", "docs/status.md")
                (root / "README.md").unlink()
                added_name = "new-file.txt" if os.name == "nt" else "new\nfile.txt"
                (root / added_name).write_text("unknown")
                git("add", "-A")
                git("commit", "-m", "rename delete add")
                renamed = git("rev-parse", "HEAD").decode().strip()
                paths = POLICY["changed_paths"]({"before": head, "after": renamed}, "push")
                self.assertEqual(
                    set(paths), {"README.md", "runtime.txt", "docs/status.md", added_name}
                )
                self.assertEqual(POLICY["classify"](paths)["full"], "true")
                event = {"pull_request": {"base": {"sha": base}, "head": {"sha": renamed}}}
                self.assertEqual(set(POLICY["changed_paths"](event, "pull_request")), set(paths))
                self.assertEqual(
                    POLICY["plan"]({"before": "0" * 40, "after": renamed}, "push", False)["full"],
                    "true",
                )
                (root / ".git/shallow").write_text(base + "\n")
                self.assertEqual(POLICY["plan"](event, "pull_request", False)["full"], "true")


class ContractTests(unittest.TestCase):
    def test_approved_contract_and_rejection_of_schema_drift(self) -> None:
        VALIDATION["check_contract"](ROOT)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = json.loads((ROOT / "tools/openspec/platform-contract.json").read_text())
            for name in [*manifest, "tools/openspec/platform-contract.json"]:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())
            VALIDATION["check_contract"](root)
            schema = root / "openspec/schemas/platform-minimal/schema.yaml"
            schema.write_text(schema.read_text() + "# unapproved drift\n")
            with self.assertRaisesRegex(ValueError, "differs"):
                VALIDATION["check_contract"](root)

    def test_active_change_validation_and_checksum_guard(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pins = root / "tools/openspec"
            pins.mkdir(parents=True)
            (pins / "version").write_text("1.15.0\n")
            binary = root / ".tools/openspec/1.15.0/openspec"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b"synthetic executable")
            (pins / "SHA256SUMS").write_text(hashlib.sha256(binary.read_bytes()).hexdigest())
            processes = Mock()
            processes.check_output.return_value = "1.15.0\n"
            with patch.dict(
                VALIDATION["main"].__globals__,
                ROOT=root,
                check_contract=Mock(),
                subprocess=processes,
            ):
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 2)
                (root / "openspec/changes/archive").mkdir(parents=True)
                processes.reset_mock()
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 2)
                (root / "openspec/changes/example").mkdir()
                processes.reset_mock()
                VALIDATION["main"]()
                self.assertEqual(processes.run.call_count, 3)
                self.assertEqual(
                    processes.run.call_args.args[0],
                    [
                        str(binary),
                        "validate",
                        "--changes",
                        "--strict",
                        "--json",
                        "--no-interactive",
                    ],
                )
                processes.run.side_effect = subprocess.CalledProcessError(1, "openspec")
                with self.assertRaises(subprocess.CalledProcessError):
                    VALIDATION["main"]()
                processes.reset_mock()
                binary.write_bytes(b"tampered")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    VALIDATION["main"]()
                processes.check_output.assert_not_called()
                processes.run.assert_not_called()

    def test_workflow_contracts(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        release = (ROOT / ".github/workflows/release.yml").read_text()
        self.assertNotIn("paths-ignore:", ci)
        self.assertNotIn("pull_request_target:", ci)
        self.assertIn("value: ${{ jobs.windows-executable.outputs.artifact-id }}", ci)
        self.assertIn("uses: ./.github/workflows/ci.yml", release)
        self.assertIn("needs: [changes, workflows, openspec, test, windows-executable]", ci)
        self.assertIn("CI_REUSABLE: ${{ toJSON(inputs) != '{}' }}", ci)
        for command in ("build_windows", "check_windows_exe", "smoke_windows", "package_release"):
            self.assertIn(f"python scripts/{command}.py", ci)
        # The release publishes the files that CI tested, without rebuilding them.
        self.assertIn("artifact-ids: ${{ needs.build.outputs.windows-artifact-id }}", release)
        for script in ("build_windows", "package_release"):
            self.assertNotIn(script, release)
        for workflow in (ci, release):
            actions = re.findall(r"uses: (?!\./)(\S+)(.*)", workflow)
            self.assertTrue(actions)
            for action, comment in actions:
                self.assertRegex(action, r"@[0-9a-f]{40}$")
                self.assertRegex(comment, r"^ # v\d+\.\d+\.\d+$")
            self.assertEqual(
                workflow.count("uses: actions/checkout@"),
                workflow.count("persist-credentials: false"),
            )

    def test_workflows_use_the_pinned_uv(self) -> None:
        version = (ROOT / "tools/uv/version").read_text().strip()
        pins = {line.split()[0] for line in (ROOT / "tools/uv/SHA256SUMS").read_text().splitlines()}
        used = set()
        for name in ("ci.yml", "release.yml"):
            workflow = (ROOT / ".github/workflows" / name).read_text()
            self.assertEqual(
                workflow.count("uses: astral-sh/setup-uv@"),
                workflow.count(f"version: '{version}'"),
            )
            for line in re.findall(r"checksum: .*", workflow):
                used.update(re.findall(r"[0-9a-f]{64}", line))
        self.assertEqual(used, pins)


if __name__ == "__main__":
    unittest.main()
