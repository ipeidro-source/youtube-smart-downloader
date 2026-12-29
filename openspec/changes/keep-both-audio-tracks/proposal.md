## Why

With "Audio only", two requests such as "Original / default" and "Spanish (any region)" can select different tracks with the same language label. Both would have the same name, so only the track of the first request is saved, although both requests are recorded as downloaded ([#100](https://github.com/ipeidro-source/youtube-smart-downloader/issues/100)).

## Decided by the owner

- It is solved in version 0.4.2.
- If two files have the same name, one of them gets an ending, so both are saved. The owner suggested "Default" and accepts other ideas.

## What Changes

- **One file for each different track.** Two requests that select the same track still give one file.
- **An ending only when it is needed.** If a video offers several tracks with the same language and format, the best one keeps the normal name. Another one that is saved gets an ending after the language:

| Tracks selected in Spanish | Files |
|---|---|
| One track for every request | `Title [id].es.m4a` |
| Two M4A, for Spanish and for Original | `Title [id].es.m4a` and `Title [id].es.original.m4a` |
| Two M4A, for Spanish and for Automatic | `Title [id].es.m4a` and `Title [id].es.automatic.m4a` |
| Three M4A, one for each of the three | The three names above |
| One M4A and one Opus | `Title [id].es.m4a` and `Title [id].es.opus`, without an ending, because the names are already different |

- **Archive:** the file of one track no longer records the request of another one.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| Text of the ending | `original`, not "Default": in the application, the default audio is the one that a video plays first |
| Automatic | It has its own ending, `automatic`. A track that Original also selects always gets `original` |
| What decides the name | The tracks that the video offers, not the requests or the files of the folder. The name is the same in any order and in any session |
| Consequence of the previous one | If only Original is requested and the video has a better track with the same language and format, the file already gets `original` |
| File of an earlier session with the same name | As today: it is not changed, the log and the report say so, and the request is not recorded. No other name is tried |

## Capabilities

### Modified Capabilities

- audio-files: one file for each different track, and its name when several have the same language and format.

## Impact

- `core.py`, `engine.py` and their tests. No new dependencies, settings or controls.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md` and `docs/architecture.md`.
- It is implemented after `choose-audio-quality`, because both change the same code.

## Out of Scope

- Changing which track each request selects.
- Videos: their audio tracks are inside one file and have no name conflict.
- Subtitles.

## Constraints

- A file without conflict keeps the name that it has today.
- An existing file is never overwritten.
- The format of the archive does not change.

## Acceptance Criteria

- Two requests that select different tracks with the same language save both, in any order and with both qualities.
- Two requests that select the same track give one file, and both are recorded.
- The same track has the same name in any order of the languages, in one session or in several.
- If one of the two files fails, only the request of the other one is recorded, and repeating the download only requests the one that failed.

## Tests

- **Unit**, with synthetic metadata: Original, Automatic and a language in pairs and the three together, in every order and with both qualities; tracks of different formats; tracks without language; the fallback to the original audio; one session or several; a file that already exists; and one failure of two.
- **Integration**, with the real yt-dlp and FFmpeg and a local server: two AAC tracks with the same language and different bitrate give two valid files, each with its own audio.
- Ruff, mypy, pytest and OpenSpec validation. The unit tests also run on Windows in CI.
- **Manual:** none. There is nothing new in the window, and no known video has this case.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the delta and archiving the Change happen after acceptance.
