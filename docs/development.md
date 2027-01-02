# Development

Python 3.11+. The application is packaged for Windows x64, Linux x64 and, as a preview, macOS arm64. The tests, including the ones of the interface, run on the three systems.

## Environment

[uv](https://docs.astral.sh/uv/) manages Python and the packages. `tools/uv/version` pins uv, `.python-version` the interpreter and `uv.lock` every package with its hash.

From the repository root, or with the **Bootstrap environment** task of VS Code:

```powershell
# Windows x64
powershell -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
```

```bash
# Linux x64, including WSL2
bash scripts/bootstrap.sh
```

The script uses the uv in PATH if it is the pinned version. Otherwise it installs it in `.tools/uv` after checking its SHA-256, without changing PATH. VS Code terminals find it there; for other terminals, the script prints the command to run first. Then it creates `.venv` and runs the lint, format and type checks.

It does not install system packages; it warns if a command listed in `tools/system-commands.txt` is missing. Use separate clones for Windows and WSL, because each system needs its own `.venv`.

Both scripts are copies from engineering-standards, named with their version in the first lines: do not edit them here.

Run the application with `uv run --locked python -m youtube_smart_downloader`.

Media integration tests also need FFmpeg and ffprobe in PATH and use local synthetic media; the environment includes the yt-dlp version that they validate. The tests of the interface open real windows. On Linux without a screen they need `Xvfb` in PATH, which the tests start by themselves; without it they are skipped, and in CI they fail.

### Updates

- **Packages and GitHub Actions:** Dependabot opens weekly Pull Requests, with the same CI and review as any other. By hand: `uv lock --upgrade-package <name>`, then `uv sync --locked`.
- **Python:** change `.python-version`. The packages include that interpreter: review the tables of `scripts/third_party.py` with the `PYTHON.json` and the licenses of the complete archives of [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases), update `licenses/` and `docs/THIRD_PARTY.md`, and test the packages.
- **uv:** change `tools/uv/version`, `tools/uv/SHA256SUMS` and the version and checksums in the workflows; a test checks that they match. `required-version` in `pyproject.toml` is a range because Dependabot runs its own uv, usually a few releases older. If Dependabot reports an unsupported uv version, widen the range.
- **actionlint:** change `tools/actionlint/version` and `tools/actionlint/SHA256SUMS`.
- **FFmpeg of the macOS tests:** change `tools/ffmpeg-macos/version` and `tools/ffmpeg-macos/SHA256SUMS`, with the checksum of the [release](https://github.com/jauderho/ffmpeg4apple/releases) and without the `./` before the name. Homebrew's FFmpeg does not serve: it has neither the DASH demuxer nor libvorbis.

## Validation commands

```powershell
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest -q
```

`tests/unit` needs no external tools and takes a few seconds: use `uv run --locked pytest -q tests/unit` while editing. `tests/integration` downloads synthetic media with the real yt-dlp and FFmpeg. Its synthetic media are in `tests/media`; to replace them, change `scripts/create_test_media.py` and run `uv run --locked python scripts/create_test_media.py`. The tests only create, once in each test process, the files that depend on how the installed FFmpeg divides the media. `tests/test_ci_policy.py` stays at the root because CI runs it on its own, with only the standard library.

`uv run --locked pytest -q -n auto tests/integration` runs the integration tests in parallel, as CI does. Do not use `-n` with the others: they open windows, which take the focus from each other.

`tests/integration/real_downloads.py` downloads the real tools from GitHub, checks and runs them, and uses them for temporal ranges over HTTPS with a local server. Its name leaves it out of the commands above and of `CI result`, because GitHub can fail without any error here. When something about the tools changes, run it on the three systems as [one test on one system](#run-one-test-on-one-system), or on your computer with `uv run --locked pytest -q tests/integration/real_downloads.py`. On Windows, the test that trusts in a temporary certificate only runs in CI, because it adds it to the computer.

Add `--cov` to the pytest command to measure line and branch coverage of `src`.

OpenSpec, on Linux x64 or WSL2:

```bash
bash scripts/install-openspec.sh
python scripts/validate_openspec.py
```

## Application packages

```powershell
uv run --locked python scripts/build_application.py
uv run --locked python scripts/package_release.py
uv run --locked python scripts/check_package.py
uv run --locked python scripts/check_update.py  # Not on macOS
```

These commands build the package of the system in use, in `dist`, and do not publish anything. `build_application.py` uses the recipe `scripts/application.spec` and writes the notices of what it includes: it stops if a library is unknown or its license is missing. `check_package.py` extracts the package as a user does, checks its documents, version and, on macOS, its signature, starts the application, and checks that an external program does not receive its libraries. It opens a window: on Linux without a screen, run it with `xvfb-run --auto-servernum`. `check_update.py`, which also opens windows, builds small temporary executables that replace themselves, correctly and with each failure, and checks that the packaged application can take the place of an earlier version.

### Test the update by hand

On Windows and Linux, an executable built with `--update-origin` looks for new versions in a local server instead of GitHub. `check_package.py` rejects it, so it cannot be published. Change the version in `pyproject.toml` only in a temporary copy, and run `uv sync` in it before each build:

```powershell
uv run python scripts/build_application.py --update-origin http://127.0.0.1:8765 --dist-dir <folder>
uv run --locked python scripts/serve_update.py <new version> <its number> --download-seconds 20
```

The new version is the file that a release has for the system: the executable on Windows, and the `tar.gz` of `package_release.py` on Linux. Start the older executable while the server runs. Set `APPDATA` and `LOCALAPPDATA`, or on Linux `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and `XDG_DATA_HOME`, to temporary folders first, so that the test uses neither your preferences nor your cache of releases.

## Releases

Only the owner publishes, once the Pull Request that changes the version in `pyproject.toml`, the only place that declares it, is merged into `main`:

1. Open **Actions > Release > Run workflow**, in a browser or on a phone.
2. Keep `main` in **Use workflow from**, enter the version without `v`, such as `1.2.3`, and confirm.

The release workflow then:

1. checks that the version entered is the one of the project, that the run is on `main` and that neither the release nor its `vX.Y.Z` tag exists, and shows in the run summary the commit and the changes since the last release, so that the run can still be cancelled;
2. runs the full CI on that commit, which builds, packages and tests the application on the three systems;
3. requires that the tests passed on macOS and that the packages of the three systems exist, checks the hashes and origin of those same files, repeats the first checks and publishes the files, without rebuilding anything. GitHub creates the tag on that commit when the release is published, with all its files. If something fails before, there is no tag and no release;
4. checks that the tag points to that commit.

Do not merge anything into `main` until it finishes. GitHub can refuse to create the tag if the commit is no longer the last one of `main` and it changes a workflow.

Each release contains the executable and the portable ZIP of Windows, the `tar.gz` of Linux, the ZIP of the macOS preview, `SHA256SUMS.txt` and `PROVENANCE.json` (commit, CI run and versions of Python, PyInstaller and uv, also for each system). Installed versions update themselves from the releases, so they depend on these names, on the `vX.Y.Z` tag and on immutable releases, a setting of the repository.

Do not push tags or create the release by hand from **Releases**: a tag starts nothing, and the workflow stops if the tag or the release exists.

**If it fails** for an external reason, use **Re-run failed jobs** or **Run workflow** again. If only the last check fails, the release is already published: compare its tag with the commit in the run summary. A tag is never moved or deleted. A failed attempt can leave a draft in **Releases**, which can be deleted. The workflow never replaces an existing release: to repeat a published one, create a new version.

## CI validation

`scripts/ci_policy.py` and `tests/test_ci_policy.py` are copies of the version of engineering-standards named in their first line, and CI rejects local changes through `tools/ci-policy/SHA256SUMS`. The settings of this repository are in `.github/ci-policy.toml`: the documentation-only paths and when each job is required. A new job in `CI result` must be added there too.

The CI workflow runs on pull requests to main, pushes to main, manual runs and reusable calls. `changes` runs standard-library policy regression tests before emitting a plan. It checks full Git history, uses the PR merge base against the PR head (or push before/after), and reads a NUL-delimited diff with rename detection disabled so both rename paths are classified. Added, modified and deleted paths share the same conservative rules. Empty comparisons, missing commits, shallow history, invalid events or detection errors require full validation. If the detection job itself fails, full downstream validation is attempted and the final gate fails.

| Changes / invocation | Policy tests | OpenSpec | Test environments and coverage | Packages of Windows and Linux |
|---|---|---|---|---|
| Only README.md, AGENTS.md, docs/architecture.md, docs/claude-project.md, docs/development.md, docs/product-requirements.md, docs/roadmap-agent.md, docs/status.md, docs/usage.md, CLAUDE.md, SECURITY.md | Yes | No | No | No |
| Only recognized OpenSpec documents (approved config/schema/templates, capability spec.md, Change proposal/design/tasks/.openspec.yaml and delta specs, including archives) | Yes | Yes | No | No |
| General documents plus openspec/ | Yes | Yes | No | No |
| LICENSE, docs/PRIVACY.md, docs/THIRD_PARTY.md, docs/UNINSTALL.md | Yes | Yes | Yes | Yes |
| Source, tests, scripts, dependencies, workflows, assets or any unlisted file | Yes | Yes | Yes | Yes |
| Mixed with any full-validation path, detection uncertainty or empty comparison | Yes | Yes | Yes | Yes |
| Manual, reusable (including release), tags or unsupported event | Yes | Yes | Yes | Yes |

A push to `main` follows the same table, but only runs the test environment that measures coverage (Windows with Python 3.12) and does not build the packages. The Pull Request already checked the rest on the same content, because the ruleset requires an up-to-date branch. To repeat everything on `main`, run the CI workflow by hand.

README.md is an explicit exception: the package build reads it as package description, but the packages consume notices from LICENSE and docs/{PRIVACY,THIRD_PARTY,UNINSTALL}. Changes to README prose do not affect runtime or the portable release contract. No blanket docs/, openspec/ or Markdown extension exemption exists. Unrecognized files even inside openspec/ require full CI; recognized documentary paths are explicit contract files or the standard capability/Change layouts. Reusable calls are recognized by the presence of the declared input context, even if a caller supplies `full-validation: false`; they always run fully.

The tests of each environment are in `tests.yml`, which the CI workflow calls for Windows with Python 3.11, 3.12 and 3.13, Linux and macOS. The fast tests run first, one at a time, and then the integration tests in parallel.

`package.yml` builds, packages and tests the application on one system, after its tests. `release-files` joins the three packages, with one `SHA256SUMS.txt` and one `PROVENANCE.json`, after checking that all come from the same commit and run.

`CI result` does not wait for the jobs `macos`, `macos-application` and `release-files`, because GitHub can take long to assign a macOS runner, or assign none: its failure is visible in the Pull Request, but does not block it. A release does require it: nothing is published unless the tests and the package finish correctly on macOS in that run. If GitHub has no runner, use **Re-run all jobs** later: GitHub may not count that job as failed. Look at it before each merge too, because nothing else warns of a failure on macOS.

`Workflow validation` checks the workflows with a checksum-verified actionlint on every run, whatever the plan says.

The `CI result` job runs with `always()` after all jobs. It requires successful detection, valid plan outputs and success from every required job. A required failure, cancellation, missing result or skip fails the gate. Optional jobs may succeed or be skipped; optional failures/cancellations also fail. Matrix fail-fast remains disabled, preserving the results of all the environments. A failed OpenSpec or final gate prevents the reusable workflow from succeeding and blocks publication.

### Run one test on one system

To find the cause of a failure that only happens on one system, use **Actions > Tests > Run workflow** instead of the complete CI. Choose the branch, and enter the file or test, the system, the version of Python and the repetitions, for a failure that is not constant. Use a branch without a Pull Request, because each push to one starts the complete CI. The result does not count for `CI result`: push the correction to the Pull Request when the test passes.

### Coverage

There is no minimum coverage, but it must not drop. `coverage` takes the report of the tests on Windows with Python 3.12, shows it in the run summary and compares it with the latest `coverage-baseline` artifact of `main`. A Pull Request fails if line or branch coverage drops by more than 0.1 points. If there is no baseline, because none was published or it expired after 90 days, the job passes with a warning; the next push to `main` that changes code publishes a new one.

To accept a justified drop, state the reason in the Pull Request; the owner adds the label `coverage:accepted-drop` and re-runs the `coverage` job.

### OpenSpec

OpenSpec installation copies only the standalone installer, version and SHA-256 pin from AI-Development-platform commit `91254f3a6555d95f314a892b97604cbc1180dc5a`. The public Fission-AI/OpenSpec release asset is downloaded over HTTPS; no platform credentials, global CLI or alternate distribution are used. The installer verifies checksum before execution and exact version. `scripts/validate_openspec.py` rechecks both and invokes the executable by absolute path with telemetry disabled. It validates `platform-minimal`, consolidated specs with strict JSON validation, and `validate --changes --strict --json --no-interactive` only if active change directories exist. It never applies or archives Changes.

`tools/openspec/platform-contract.json` records the four approved config/schema/template Git blob identities from that same immutable platform baseline. Validation requires identical file membership and content (normalizing checkout CRLF); schema/config/template drift fails, even if the CLI accepts its syntax. Approved platform contract changes require explicit review and a corresponding manifest/provenance update. There is no runtime dependency on the private platform repository.

### Actions and runners

Every Action is pinned by commit SHA with its version in a comment, and Dependabot updates both. A policy test rejects tags. Check that a new version runs on a supported Node.js runtime. Checkouts do not keep the token (`persist-credentials: false`). Ubuntu remains 24.04. CI pins Windows Server 2025 and macOS 26 on Apple Silicon (arm64), the minimum that the FFmpeg for macOS declares, instead of the moving latest aliases; the [runner image support table](https://github.com/actions/runner-images#available-images) confirms that both are available.

### Branch protection

The active repository ruleset [Protect main branch](https://github.com/ipeidro-source/youtube-smart-downloader/rules/27265192) requires a Pull Request and the `CI result` check from GitHub Actions, and prevents deletion and force-push (read on 2026-12-20). The individual test and build jobs are not required directly, because documentation-only Pull Requests skip them intentionally; `CI result` evaluates them against the plan. Do not rename that job without updating the ruleset.

Linux and macOS checks do not establish Windows GUI/build correctness, and the virtual screen of CI does not represent a window manager. Syntax validation and policy tests supplement actual hosted runner evidence.
