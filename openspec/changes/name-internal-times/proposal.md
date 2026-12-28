## Why

Some timeouts and polling intervals are unnamed literals in the code ([#70](https://github.com/ipeidro-source/youtube-smart-downloader/issues/70)). The reason of each value is not visible, and changing one that is repeated means finding every copy. `AGENTS.md` asks for a name, with its unit, and one place that defines it.

Nothing fails for the user: this is technical debt with priority P3.

## What Changes

Each of these times gets a named constant with its unit, in the module that uses it. The values stay the same. The names are a proposal; the implementation can adjust them.

| Module | Value now | Use | Constant |
|---|---|---|---|
| `processes.py` | 5 s, four times | Limit for `taskkill` and for a stopped process to end | `_STOP_TIMEOUT_SECONDS` |
| `processes.py` | 0.1 s, three times | Interval to check if it has to stop, while it passes or reads the output or waits for the process to end | `_POLL_SECONDS` |
| `processes.py` | 2 s | Limit for the thread that reads the output to end | `_READER_TIMEOUT_SECONDS` |
| `tools.py` | 10 s | Limit to list the impersonation targets of yt-dlp | `IMPERSONATION_TIMEOUT_SECONDS` |
| `winget.py` | 12 s, a literal and `PIN_TIMEOUT_SECONDS` | Limit for a query to winget, of a package or of the pins | `QUERY_TIMEOUT_SECONDS`, which replaces `PIN_TIMEOUT_SECONDS` |
| `app.py` | 100 ms, four times | Interval to check the background work: its events, a previous tool check and the end of the work before closing | `POLL_MILLISECONDS` |
| `app.py` | 200 ms | Delay of the first tool check after opening the window | `TOOL_CHECK_DELAY_MILLISECONDS` |
| `app.py` | 300 ms | Delay of the startup check of the executable (`--smoke-test`) | `SMOKE_TEST_DELAY_MILLISECONDS` |
| `tools_view.py` | 50 ms, twice | Interval to check if a modal window is already on screen | `MODAL_POLL_MILLISECONDS` |

The observable behavior does not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No requirement changes, so this Change has no deltas and declares `skip_specs: true` in `.openspec.yaml`, the option of OpenSpec for a refactor.

## Impact

- `processes.py`, `tools.py`, `winget.py`, `app.py` and `tools_view.py`, in `src/youtube_smart_downloader/`.
- No changes in dependencies, preferences, interface, reports or user documentation.

## Out of Scope

- Changing any value, or making it a setting. They are polling intervals, short internal delays and technical timeouts, which `AGENTS.md` keeps as constants.
- Times that already have a name, such as `_EXIT_SECONDS` or those of `limits.py` and `tool_releases.py`.
- Literals that are not times, such as the size of the output queue, the lines kept for an error or the length of a message. The rule only applies to new and modified code, and #70 only covers times.
- A shared module of constants, or an automatic check that rejects new literals.

## Constraints

- One constant for each purpose. Two values that are equal by coincidence in different modules, such as the 0.1 seconds of `processes.py` and the 100 milliseconds of `app.py`, stay separate.
- A comment gives the reason of a value only if it is known. It is not invented.

## Acceptance Criteria

- Each time in the table has one named constant with its unit, defined once and used in all its places.
- In `src/`, no timeout, wait or timer of the window receives a numeric literal.
- Every value is the same as before, and nothing else changes in the code.

## Tests

- The existing tests pass without modifications. Some of them check the values with literals, such as the 100 milliseconds of the window, so they would detect a change there.
- No new tests: there is no new behavior. The review compares each value with the previous one, because the tests do not cover all of them.
- Ruff, mypy, pytest and OpenSpec validation. `CI result` includes the tests on Windows and the startup of the executable.
- Manual, on Windows: none needed.

## Definition of Done

Code and this Change independently reviewed, and `CI result` green. Archiving the Change happens after acceptance and does not modify the consolidated specifications.
