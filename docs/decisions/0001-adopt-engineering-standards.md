# 0001 — Adopt engineering-standards

Status: accepted by the owner on 2026-12-26.

## Context

The owner's repositories used different tooling, document names and agent instructions. [engineering-standards](https://github.com/ipeidro-source/engineering-standards) v1.0.0 defines common rules for all of them. The previous `AGENTS.md` required setuptools/pip and did not allow tooling migrations.

## Decision

Adopt the standard with the Python profile, in a series of reviewed pull requests without functional changes: instructions and documents, a deterministic cancellation test, uv and a single version source, CI hardening and Dependabot, release, strict lint and types, typed tests, and the common CI policy with coverage.

New functional work waits until the series is complete.

## Consequences

- setuptools/pip will be replaced by uv, so the embedded Python interpreter of the executable changes and needs a manual check on Windows.
- `docs/PRIVACY.md`, `docs/THIRD_PARTY.md` and `docs/UNINSTALL.md` keep their names because they ship with the executable.
- Until the series is complete, `docs/development.md` describes the tooling that is actually in use.

## Outcome

The series is complete with v1.1.0 of the standard, which added the common CI policy. One deviation remains: `required-version` of uv is a range and `tools/uv/version` pins the exact version, because Dependabot runs its own uv.
