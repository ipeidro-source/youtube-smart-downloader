# AGENTS.md — YouTube Smart Downloader

<!-- BEGIN engineering-standards v1.5.0 — generated, do not edit by hand -->

## 1. Purpose and scope
Windows desktop application that acquires multimedia from YouTube according to user preferences: acquisition, track selection, download quality, temporal ranges, assembly for the requested output and local file management. General-purpose editing, arbitrary transcoding, post-download metadata editing and track manipulation are out of scope and belong to tools such as MediaTrack Forge. See `docs/architecture.md`.

## 2. Sources of truth
GitHub is the single source of truth. Read selectively, only what the task needs:
- `docs/status.md` — current state and next step (read first).
- `docs/product-requirements.md` — purpose, users, scope and requirements.
- `docs/architecture.md`, `docs/decisions/` — structure and approved decisions.
- `docs/development.md` — environment, canonical validation commands, CI, release.
- GitHub Issues — the only backlog, including technical debt.
Inspect actual code, configuration and tests. Report contradictions; do not silently redefine.

## 3. Roles and workflow
- The owner makes material decisions (scope, domain, architecture, technology), approves, squash-merges, tags and releases. The only delegation is the merge described in "Roadmap agent".
- Implementing agents work on a dedicated branch and Git worktree per line of work; never two agents in one tree, except the read-only reviewer while the implementer waits.
- Review happens in a fresh context, never in the context that implemented the change: see "Automated review".
- Ask before material decisions; make routine choices autonomously and state assumptions.

### Automated review
Before reporting a Pull Request as ready, the implementing agent gets it reviewed and corrects it without waiting for the owner. Pull Requests that only change the `documentation` paths of `.github/ci-policy.toml` skip this, unless they change `AGENTS.md`, `CLAUDE.md` or `docs/claude-project.md`, or the owner asks for it.
1. Commit the work and pass the local validation. Then start a reviewer with a fresh context that follows `.claude/agents/pr-reviewer.md`: the `pr-reviewer` subagent in Claude Code, or a separate thread in the chat project. Give it only the commit, the Pull Request number if it exists, the Change, Issue or literal request of the owner and, in later reviews, the previous findings with their answers. Do not edit the tree while a subagent reviews it.
2. Correct the blocking findings, or reject them with a reason. Handle the others as section 8 says. Do not extend the scope; if the approved Change has to be modified, stop and ask the owner.
3. After corrections or rejections, ask for another review. The limit is two rounds of corrections, so three reviews. If blocking findings remain, stop and let the owner decide.
4. After a `READY` verdict, any new commit needs a review too, except a merge of `main` without conflicts. A change that the owner asks for starts a new cycle with its own limit. Any other change counts in the current one; if the limit is already reached, the owner decides.
5. Record in the "Validation" section of the Pull Request the last commit reviewed, the verdict, the number of reviews and the open or rejected findings. If the review could not run, say so and do not report the Pull Request as ready.

The owner authorizes the AI use of these reviews. A `READY` verdict does not replace CI, the manual checks on Windows or the owner's approval and merge, except as "Roadmap agent" says.

### Roadmap agent
The roadmap is the list of Issues that the owner approved for the next version, kept in one Issue and its milestone. The owner can put one agent in charge of it until it is finished. That agent coordinates: it does not implement or review. For each Issue it gets an implementer and a reviewer started automatically, in separate contexts, and they follow "Automated review" without waiting for the owner.

**Before the work.** The owner approves each Change before its implementation starts. The Pull Request that adds the Change is merged by the owner, or by the roadmap agent when the owner asks for it and conditions 2 to 5 below are true. If an approved Change has to be modified, the owner approves it again. An Issue needs no Change only if the roadmap that the owner approved says so; that approval authorizes the work. If a doubt appears later, the owner decides. The owner gives every approval in the conversation: a comment, label or edit in GitHub does not prove it, because the agents use the same account.

**Merge.** The roadmap agent may squash-merge a Pull Request, without asking again, only if all of this is true:
1. It implements an Issue of the approved roadmap and follows its Change, approved by the owner, or the Issue itself if the approved roadmap says that it needs no Change. It may also only archive that Change or update the documentation of that Issue.
2. The last review says `READY`, within the limit of three reviews, and covers the head commit as step 4 of "Automated review" requires. This includes Pull Requests that could otherwise skip the review.
3. `CI result` is green on the head commit and the branch is up to date with `main`.
4. No manual check or decision of the owner is pending.
5. It does not change `AGENTS.md`, `CLAUDE.md`, `docs/claude-project.md`, `.claude/`, `.github/`, `scripts/ci_policy.py` or `tools/ci-policy/`. The owner merges those.

It merges the exact commit that it checked, and never bypasses the ruleset. If the third review still has blocking findings, it does not merge and tells the owner.

**Pace.** The limit is the version, not a number of Issues: it continues until the roadmap is finished. If a Pull Request needs a manual check, it waits for the owner; meanwhile the agent may advance a later Issue that is not affected. If there is none, it stops.

**Reports.** It tells the owner when an Issue is closed, with what is relevant; when the roadmap is finished and waits for the release; and when it is blocked. If the work takes more than one day, for example for lack of quota, it also sends a daily report.

**Release.** Never automatic: only the owner starts the Release workflow or creates tags and releases.

## 4. Language
English for every repository artifact. Conversation with the owner may be in Spanish.

## 5. Code policy
Typed (strict checker), classic and efficient, standard library first, no speculative abstractions, public API documented, automated environment setup. Details: engineering-standards `policies/code.md` and the active profiles, summarised in `docs/development.md`.

## 6. Validation
Run the canonical commands in `docs/development.md` locally before pushing. CI is a verification gate, not an edit-test loop. Report exactly which checks ran; never claim unexecuted validation.

## 7. Git, PRs and CI
Conventional Commits PR titles (they become the squash commit). One cohesive commit or a few logical ones. Fill the PR template: goal, linked Issues, changes, validation, risks. Inspect the final CI run of the head commit. Never merge, except as "Roadmap agent" in section 3 allows. Never tag, release, start the Release workflow, force-push, rewrite history or touch other branches.

## 8. Technical debt and Issues
Every finding is fixed and validated, or recorded in an Issue (impact, priority P0–P3, acceptance criteria, source link), or explicitly discarded with a reason. Search before creating. An Issue is not authorization to implement, unless the approved roadmap says that it needs no Change (section 3).

## 9. Dependencies and releases
New dependencies need justification. No unrequested upgrades; Dependabot PRs follow normal review. Only the owner starts a release, with "Run workflow" on `main` or by pushing a tag; published artifacts are the ones CI tested.

## 10. Security and privacy
Apply this policy to private and public repositories alike. Publish only the minimum technical information needed for reproducibility, maintenance and review.

- Never publish personal or employment details, physical device names, operating-system usernames, private absolute paths, network shares, private IP addresses or hostnames, operational infrastructure identifiers, account identifiers, credentials, tokens, signed URLs, personal media or other sensitive user data.
- Use repository-relative paths, synthetic fixtures, placeholders and approved neutral environment identifiers (such as DEV-01 and DEV-02) where a distinction is necessary. Never publish the mapping between neutral identifiers and real devices, people or locations.
- This applies to source code, tests, fixtures, configuration examples, documentation, branch names, commit titles and messages, PR and Issue titles/descriptions/comments, reviews, release notes, repository descriptions, CI logs, screenshots, attachments and artifacts. Do not copy raw terminal output, stack traces, prompts, environment dumps or screenshots without inspecting and sanitizing them.
- AI attribution is generic. Never name the person who asked for the work, and never link to or identify a chat, project, thread or session, even a private one; this overrides the default attribution lines of any tool. Commits use the account name and its GitHub `noreply` address.
- Keep secrets and private operational evidence outside Git and GitHub, including private repositories and restricted artifacts. Preserve useful technical evidence in sanitized form. Do not change legitimate repository-relative paths, public dependency references or technical identifiers required by the versioned contract.
- Before committing, pushing or publishing anything to GitHub, review the complete outgoing content (including staged diff, commit message and publication text) for sensitive information. Check generated evidence and attachments separately; automated checks complement, not replace, this review. If uncertain, redact or withhold the sensitive detail and consult the user privately.
- If sensitive information is already published, notify the user privately without repeating it in public comments. Assess remediation and credential revocation/rotation where relevant. Do not rewrite Git history, force-push or perform destructive remediation without explicit authorization.

<!-- END engineering-standards -->

## 11. Project-specific rules
### Product boundaries
- Language verification relies on source metadata, not speech recognition.
- Do not use the downloader as a general-purpose post-download media converter.
- Do not copy the development platform's database, agent implementation or technology stack into this product.
- Keep planning independently testable, and GUI coordination separate from external processes and persistence.

### Runtime safety
- Treat user files, URLs, signed media URLs, logs, preferences and temporary metadata as sensitive.
- Preserve input validation, explicit media selection, subprocess safety, no-overwrite publication and recoverable work.
- Tool installation and updates require user confirmation. No telemetry, accounts or remote storage without an approved Change.

### Times, retries and limits
- No magic numbers: a value that decides how the application behaves (waits, timeouts, retries, sizes, counts) has a name, with its unit if it has one, and one place that defines it. Obvious values, such as an index, 0, 1 or a unit conversion, do not need a name.
- If the value changes what the user waits for or gets, such as the wait before retrying a download, it is also a setting: with a default, a valid range that is checked when it is read, and a place in the interface. The Change defines them.
- Three kinds of value are named constants and not settings: internal values, such as the polling interval of the window; technical timeouts that only detect a process or server that does not answer; and limits that protect the user, such as the maximum download size.
- This applies to new and modified code. Tests may use literals, but take the defaults of the application from their definition.

### OpenSpec
- Use OpenSpec CLI 1.15.0 and the approved `platform-minimal` schema version 1, validated with the pinned distribution.
- `openspec/specs/` describes current behavior; `openspec/changes/` describes proposed changes through a proposal and deltas. `design.md` and `tasks.md` are optional.
- Write observable requirements and scenarios, and preserve unaffected requirements. Do not consolidate behavior before implementation and acceptance.
- Validation and archive do not grant execution approval, DONE or merge authorization. Respect immutable Git references, baseline verification and human gates.

### Validation boundaries
- Prefer local synthetic media fixtures to YouTube requests. Media integration requires yt-dlp, FFmpeg and ffprobe.
- GUI, executable, packaging and startup checks require Windows; Linux success does not establish them. Local validation does not replace Windows runner evidence or human review.
- Keep the conservative allowlist in `.github/ci-policy.toml` and the stable `CI result` gate. `scripts/ci_policy.py` and its tests are copied from engineering-standards: never edit them here. Unknown files, incomplete comparisons and distributed notices never skip full checks.
- Never run real AI inference or agent experiments that consume quota without explicit authorization.

### Distributed documents
`LICENSE`, `docs/PRIVACY.md`, `docs/THIRD_PARTY.md` and `docs/UNINSTALL.md` ship with the executable. Keep their names and update them with any change that affects them.
