# AGENTS.md

## Product scope
YouTube Smart Downloader acquires multimedia from YouTube according to user preferences. Acquisition, track selection, download quality, temporal ranges, assembly necessary for the requested output and local file management are in scope. General-purpose editing, arbitrary transcoding, post-download metadata editing and track manipulation belong to separate tools such as MediaTrack Forge. Language verification relies on source metadata, not speech recognition.

## Technology and architecture
Preserve Python 3.11+, CustomTkinter/Tkinter, yt-dlp, FFmpeg/ffprobe, Deno, setuptools/pip, pytest, Ruff, mypy, PyInstaller and GitHub Actions. Follow `docs/architecture.md` and the existing `src/youtube_smart_downloader/` layout. Do not migrate tooling or architecture to match the development platform. Keep planning independently testable, GUI coordination separate from external processes and persistence, and type annotations consistent with mypy. Avoid unrelated refactoring and speculative abstractions.

## Before working
Read applicable Specifications, documentation, code and tests. Review related GitHub Issues and Pull Requests before implementing or extending any task. Confirm scope, acceptance criteria, overlapping work and constraints. Report contradictory evidence; do not invent behavior or silently expand scope.

## SDD
Git is authoritative for code, documentation, Specifications and Changes. Use OpenSpec CLI 1.15.0 and approved `platform-minimal` schema version 1. Consolidated `openspec/specs/` describes current behavior; `openspec/changes/` describes proposed changes via proposal and deltas. `design.md` and `tasks.md` are optional. Write observable requirements and scenarios; preserve unaffected requirements. Do not consolidate future behavior before implementation and acceptance. Validate with the approved distribution; validation/archive is not execution approval, DONE or merge authorization. Respect immutable Git references, baseline verification and human gates.

## Dependencies and quality
Dependency changes require justification and review, including appropriate declarations, pins and licensing. No unrequested upgrades. Run applicable `ruff check .`, `ruff format --check .`, `python -m mypy`, `pytest -q` and existing CI checks. Preserve and extend regression tests. Prefer local synthetic media fixtures to YouTube requests. Media integration requires yt-dlp, FFmpeg and ffprobe; Windows GUI, executable, packaging and startup checks require Windows. Report skipped/unavailable/unexecuted checks and distinguish historical CI evidence. Never execute real AI inference or agent experiments consuming subscription/API quota without explicit authorization.

## Security and privacy
Treat user files, URLs, signed media URLs, logs, preferences and temporary metadata as sensitive. Never commit user data, credentials or generated media. Preserve input validation, explicit media selection, subprocess safety, no-overwrite publication and recoverable work. Tool installation/updates require confirmation. Do not add telemetry, accounts or remote storage without an approved Change. Use synthetic or sanitized fixtures.

## Git and documentation
Use a dedicated branch from the approved baseline; prefer one cohesive commit for small reviewable work. Do not mix unrelated functional, infrastructure and documentary changes. PRs describe scope, related issues/Changes, impact, validation and limitations; include applicable code, tests, documentation and consolidated Specifications. Human review and merge are mandatory. Never automatically merge, tag or publish releases without explicit authorization. Maintain README for usage, architecture for technical decisions, project-status for current state, and privacy/notices/uninstall documents for distribution contracts. GitHub Issues is the source of truth for pending work and debt; no duplicate backlog. Update affected Specifications with accepted behavior changes.

## Distribution and validation boundaries
Do not use the downloader as a general-purpose post-download media converter. Preserve the supported Windows desktop workflow and the current quality and dependency checks; Linux test success does not establish Windows GUI or packaging correctness. Run the existing full release validation for release candidates. CI validates the approved standalone OpenSpec 1.15.0, platform-minimal v1 contract, Specifications and optional active Changes when OpenSpec or non-documentary files change; manual, reusable and release runs require full validation. Maintain the conservative allowlist in scripts/ci_policy.py and the stable CI result gate; unknown files, incomplete comparisons and distributed notices must never skip full checks. Local validation does not replace Windows runner evidence or human review. Do not copy the development platform's database, agent implementation or technology stack into this product.
