## Why

YouTube offers some audio tracks also with a compressed dynamic range (DRC), which reduces the difference between quiet and loud sounds. The application only compares bitrates, so it can select one of them if its bitrate is higher than the one of the normal track ([#94](https://github.com/ipeidro-source/youtube-smart-downloader/issues/94)). The audio is complete and in the right language, but it does not sound like the original.

It was found by reading the code and reproduced with synthetic metadata. No real video with this problem is known.

## Decided by the owner

- It is solved in version 0.5.0.
- "Best quality" means the highest bitrate, as `choose-audio-quality` defines. This Change keeps it, but only compares tracks with DRC if there is no other.

## What Changes

- A track marked as DRC is selected only if no other track is eligible for the same request. It applies to videos and to "Audio only", with any audio quality.
- The order of the rules is: language, original marker, supported format ("Audio only"), preference of the extractor (Original and Automatic), **without DRC**, preferred codec and bitrate. Only the rule in bold is new.

| Tracks of the requested language | Today | With this Change |
|---|---|---|
| AAC of 128 kbps, and AAC with DRC of 130 kbps | DRC | Normal |
| Only AAC with DRC | DRC | DRC |
| AAC with DRC and Opus without it, with "Most compatible" | AAC with DRC | Opus |

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| DRC and "Most compatible" | Avoiding DRC goes before preferring AAC, as #94 asks. A file can then be `.opus` instead of `.m4a` if the only AAC track of the language has DRC. No video like that is known |
| Name of the file with "Audio only" | If two tracks with the same language and format are saved, the one without DRC has the normal name, also if its bitrate is lower |
| Audio already downloaded | It is not downloaded again and its file does not change, also if it has DRC |

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- audio-selection: adds the rule, and applies it where the bitrates are compared.
- audio-files: the same for "Audio only", and which track has the name without ending.

## Impact

- `core.py` and its tests. No new dependencies, settings, controls or report fields.
- `docs/product-requirements.md` (FR-09) changes together with this proposal. The implementation updates `docs/usage.md`, `docs/architecture.md` and `docs/status.md`.

## Out of Scope

- An option to prefer the compressed dynamic range.
- Saying in the log or in the report that the selected track has DRC.
- Detecting DRC in the sound, or in a track that yt-dlp does not mark.
- Replacing audio already downloaded.

## Constraints

- A requested language, an original track or the preference of the extractor is never replaced to avoid DRC.
- If the video has no track marked as DRC, the selection and the names do not change.

## Acceptance Criteria

- With a normal track and one with DRC and a higher bitrate, the normal one is selected for a language, Original and Automatic, in a video and with "Audio only", and with both qualities.
- If the only eligible track has DRC, it is selected and the language is not missing.
- The language, the original marker and the preference of the extractor still go first.
- The same track has the same name in any order of the languages, in one session or in several.

## Tests

- **Unit**, with synthetic metadata: the three rows of the table; a language, Original and Automatic, with both qualities, in a video and with "Audio only"; the only original track with DRC; a normal track in a format that is not supported; the mark by identifier, also with the suffixes that yt-dlp adds, and by description; notes and identifiers that only contain those letters inside another word; and the names with and without ending.
- Ruff, mypy, pytest and OpenSpec validation. The unit tests also run on Windows in CI.
- **Integration and manual:** none. The arguments of yt-dlp and the interface do not change, and no real video with this problem is known.

## Definition of Done

Code, tests and this Change independently reviewed, and `CI result` green. Consolidating the deltas and archiving the Change happen after acceptance.
