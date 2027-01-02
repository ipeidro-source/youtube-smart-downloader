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
        self.assertEqual(jobs, {"changes", "ci-result", "macos", *policy.jobs})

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

    def test_macos_does_not_block_a_pull_request_but_stops_a_release(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        for needs in re.findall(r"needs: (.*)", ci):
            self.assertNotIn("macos", needs)
        job = ci.split("\n  macos:\n")[1].split("\n\n")[0]
        self.assertIn("os: macos-15", job)
        self.assertNotIn("github.event_name", job)
        self.assertNotIn("continue-on-error", ci)
        # A job that fails, is cancelled, is skipped or never starts has no output.
        tests = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        last_step = tests.split("      - ")[-1]
        self.assertIn('echo "passed=true" >> "$GITHUB_OUTPUT"', last_step)
        self.assertNotRegex(tests, r"continue-on-error|always\(\)")
        self.assertNotIn("if:", last_step)
        self.assertIn("passed: ${{ steps.passed.outputs.passed }}", tests)
        self.assertIn("value: ${{ jobs.test.outputs.passed }}", tests)
        self.assertIn("value: ${{ jobs.macos.outputs.passed }}", ci)
        first_step = release.split("\n  publish:\n")[1].split("      - ")[1]
        self.assertIn("MACOS_PASSED: ${{ needs.build.outputs.macos-passed }}", first_step)
        self.assertIn("""run: test "$MACOS_PASSED" = 'true'""", first_step)

    def test_a_chosen_test_is_never_part_of_ci(self) -> None:
        tests = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        called, by_hand = tests.split("  workflow_dispatch:\n")
        self.assertNotIn("      test:", called)
        self.assertIn("      test:", by_hand)
        # What was entered is not trusted: no expression goes in a command.
        commands = [step.split("run: ")[1] for step in tests.split("\n      - ") if "run: " in step]
        self.assertTrue(commands)
        for command in commands:
            self.assertNotIn("${{", command)
        # Without a valid number, the loop would run no test and succeed.
        (chosen,) = (command for command in commands if "REPETITIONS" in command)
        check, loop = chosen.split("          failures=0\n")
        self.assertIn("for ((", loop)
        self.assertIn("exit 1", check)
        pattern = re.search(r'"\$REPETITIONS" =~ (\S+) ]]', check)
        assert pattern
        for valid in ("1", "50", "9999"):
            self.assertRegex(valid, pattern[1])
        for invalid in ("", "0", "-1", "1.5", "1e3", "x[$(date)]", "1 2"):
            self.assertNotRegex(invalid, pattern[1])

    def test_workflow_contracts(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        tests = (ROOT / ".github/workflows/tests.yml").read_text()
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
        for workflow in (ci, tests, release):
            actions = re.findall(r"uses: (?!\./)(\S+)(.*)", workflow)
            self.assertTrue(actions)
            for action, comment in actions:
                self.assertRegex(action, r"@[0-9a-f]{40}$")
                self.assertRegex(comment, r"^ # v\d+\.\d+\.\d+$")
            self.assertEqual(
                workflow.count("uses: actions/checkout@"),
                workflow.count("persist-credentials: false"),
            )

    def test_release_publishes_the_file_names_that_installed_versions_expect(self) -> None:
        names = {
            "YouTubeSmartDownloader.exe",
            "YouTubeSmartDownloader-*-Windows-x64.zip",
            "PROVENANCE.json",
            "SHA256SUMS.txt",
        }
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^ +dist/(\S+)$", ci, re.MULTILINE)), names)
        # All in the command that creates the release: an immutable one accepts no more files.
        command = release.split("gh release create ")[1]
        self.assertTrue(command.startswith('"$TAG" --target "$GITHUB_SHA" '))
        files = command.split("\n      - name: ")[0]
        self.assertEqual(set(files.splitlines()[-1].split()), names)
        for change in ("gh release upload", "gh release edit", "--draft", "--prerelease"):
            self.assertNotIn(change, release)

    def test_only_the_publishing_job_can_write(self) -> None:
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        tests = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        before, publish = release.split("\n  publish:\n")
        self.assertNotRegex(ci + tests + before, r":\s*write")
        self.assertEqual(re.findall(r"(\S+): write", publish), ["contents"])
        for text in (ci, tests, before):
            self.assertIn("\npermissions:\n  contents: read\n", text)
        self.assertIn("needs: [validate, build]", publish)
        self.assertNotRegex(publish, r"\n    if:|continue-on-error|always\(\)")

    def test_only_the_button_starts_a_release(self) -> None:
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        triggers = release.split("\non:\n")[1].split("\npermissions:\n")[0]
        self.assertEqual(re.findall(r"^  (\w+):", triggers, re.MULTILINE), ["workflow_dispatch"])
        self.assertIn("group: release\n  cancel-in-progress: false\n", release)
        steps = re.findall(r"python scripts/check_release\.py (\S+)", release)
        self.assertEqual(steps, ["validate", "recheck", "verify-tag"])

    def test_release_never_puts_the_entered_version_in_a_command(self) -> None:
        release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        uses = [line.strip() for line in release.splitlines() if "inputs." in line]
        self.assertEqual(set(uses), {"RELEASE_VERSION: ${{ inputs.version }}"})
        self.assertNotIn("event.inputs", release)
        self.assertNotIn("GITHUB_REF_NAME", release)

    def test_workflows_use_the_pinned_uv(self) -> None:
        version = (ROOT / "tools/uv/version").read_text().strip()
        pins = {line.split()[0] for line in (ROOT / "tools/uv/SHA256SUMS").read_text().splitlines()}
        used = set()
        for name in ("ci.yml", "tests.yml", "release.yml"):
            workflow = (ROOT / ".github/workflows" / name).read_text()
            self.assertEqual(
                workflow.count("uses: astral-sh/setup-uv@"),
                workflow.count(f"version: '{version}'"),
            )
            for line in re.findall(r"checksum: .*", workflow):
                used.update(re.findall(r"[0-9a-f]{64}", line))
        self.assertEqual(used, pins)
