"""Tests for the contracts between the workflows, the CI policy and the pinned tools."""

import re
import runpy
import unittest
from pathlib import Path

from youtube_smart_downloader.tool_releases import APPLICATION_DISTRIBUTION, Release

ROOT = Path(__file__).resolve().parents[2]
POLICY = runpy.run_path(str(ROOT / "scripts/ci_policy.py"))


class WorkflowTests(unittest.TestCase):
    def test_policy_covers_the_jobs_of_ci_result(self) -> None:
        text = (ROOT / ".github/ci-policy.toml").read_text(encoding="utf-8")
        policy = POLICY["parse_policy"](text)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        gate = re.search(r"^  ci-result:.*?needs: \[(.*?)\]", ci, re.DOTALL | re.MULTILINE)
        assert gate
        self.assertEqual(set(gate[1].split(", ")), {"changes", *policy.jobs})
        jobs = set(re.findall(r"^  ([a-z-]+):$", ci.split("\njobs:\n")[1], re.MULTILINE))
        self.assertEqual(jobs, {"changes", "ci-result", *policy.jobs})

    def test_documents_shipped_with_the_executable_need_full_validation(self) -> None:
        text = (ROOT / ".github/ci-policy.toml").read_text(encoding="utf-8")
        documentation = POLICY["parse_policy"](text).documentation
        for path in documentation:
            self.assertTrue((ROOT / path).is_file(), path)
        for name in ("PRIVACY", "THIRD_PARTY", "UNINSTALL"):
            plan = POLICY["classify"]([f"docs/{name}.md"], documentation)
            self.assertEqual(plan["full"], "true")

    def test_a_push_to_main_only_repeats_the_coverage_environment(self) -> None:
        text = (ROOT / ".github/ci-policy.toml").read_text(encoding="utf-8")
        jobs = POLICY["parse_policy"](text).jobs
        self.assertEqual([jobs["test"], jobs["coverage"]], ["full", "full"])
        self.assertEqual(jobs["windows-executable"], "heavy")
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        reduced = "fromJSON(needs.changes.outputs.heavy == 'false' && "
        self.assertIn(f"""python-version: ${{{{ {reduced}'["3.12"]' || """, ci)
        self.assertIn(f"include: ${{{{ {reduced}'[]' || ", ci)

    def test_workflow_contracts(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        release = (ROOT / ".github/workflows/release.yml").read_text()
        self.assertNotIn("paths-ignore:", ci)
        self.assertNotIn("pull_request_target:", ci)
        self.assertIn("value: ${{ jobs.windows-executable.outputs.artifact-id }}", ci)
        self.assertIn("uses: ./.github/workflows/ci.yml", release)
        self.assertIn(
            "needs: [changes, workflows, openspec, test, coverage, windows-executable]", ci
        )
        self.assertIn("CI_REUSABLE: ${{ toJSON(inputs) != '{}' }}", ci)
        for command in (
            "build_windows",
            "check_windows_exe",
            "smoke_windows",
            "check_update_windows",
            "package_release",
        ):
            self.assertIn(f"python scripts/{command}.py", ci)
        # Published executables do not include another address for their updates.
        self.assertNotIn("--update-origin", ci + release)
        # Installed versions look for these files.
        application = Release("stable", "1.2.3", APPLICATION_DISTRIBUTION)
        for name in (application.file, application.checksums):
            self.assertIn(name, release)
            self.assertIn(f"dist/{name}", ci)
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
