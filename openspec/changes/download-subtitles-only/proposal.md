## Why

Today the only way to get a subtitle is to download the whole video. That is a problem in two cases ([#47](https://github.com/ipeidro-source/youtube-smart-downloader/issues/47)):

- YouTube did not deliver a subtitle, and the video was published without it. The archive then blocks a new download to the same folder.
- The user only wants the subtitle files, for example to add them to a video with MediaTrack Forge.

## What Changes

- **What to download:** a new option in the main window, with "Video" and "Subtitles only". `download-audio-only` adds "Audio only" to it later. This Change can be delivered without that one.
- **Subtitles only:** the application saves one SRT file for each selected language, for the same sources and with the same language rules as today. It never requests video or audio.
- **Names:** the same as for the video, plus the language: `Title [id].es-419.srt`.
- **Failures:** a language that fails is reported and the others are saved. The wait and the second request after HTTP 429 are the ones that already exist.
- **Warning of an incomplete video:** when a video is published without a subtitle, the message recommends repeating the same source with "Subtitles only", instead of downloading the video again to another folder. With another source, such as one video of a list, the subfolder and the number in the name can be different.

## Proposals for the owner

They are not decided yet. Approving this Change approves them. The reasons and the alternatives are in `design.md`.

| Subject | Proposal |
|---|---|
| Controls that do not apply | They are disabled and keep their value |
| Option at startup | Always "Video"; the last choice is not remembered |
| Archive of videos | Not read and not changed. There is no archive of subtitles |
| SRT file that already exists | Not overwritten and not requested; it is reported and the work continues |
| Fragments | Supported, with the text clipped and moved as today |
| YouTube limits every subtitle of a video | The list stops, as with any other persistent block |

## Capabilities

### New Capabilities

- subtitle-files: download only the subtitles of a source, as SRT files.

### Modified Capabilities

- desktop-interface: adds the option to choose what to download.
- subtitle-selection: embedding applies when the video is downloaded, and the rate limit also covers the subtitle files.
- media-container: the container applies when the video is downloaded.
- media-segments: a fragment without text and the archive of fragments refer to the video download.
- download-execution: skipping what is already downloaded in a repeated list refers to the videos.
- output-management: the archive of videos applies when the video is downloaded, and the warning of a missing subtitle recommends the new option.

## Impact

- `app.py`, `core.py`, `engine.py`, `storage.py` and their tests. No new dependencies, settings or waits.
- The session report gains fields for what was requested and for the result of each subtitle file. The existing fields do not change.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md`, `docs/status.md`, `docs/architecture.md` and, if they mention only videos, `README.md` and `docs/PRIVACY.md`.

## Out of Scope

- Adding subtitles to an existing video, which belongs to MediaTrack Forge.
- Editing or translating subtitles, formats other than SRT, and other sources of subtitles.
- Subtitle files next to a normal video download.
- A new pause between the subtitles of one video. The wait after HTTP 429 and the pause between videos do not change.

## Constraints

- No video or audio is requested, not even at the lowest quality.
- An existing file is never overwritten, also if it appears during the download.
- The files of the archive are neither read nor written.
- Nothing changes when "Video" is selected.
- The handling of the limits of YouTube is shared with the video download, not implemented twice.

## Acceptance Criteria

- With two languages selected, two valid SRT files are saved and no video or audio is requested.
- It works for a video that is already in the archive, and the archive does not change.
- If one language fails, the other one is saved and the failure is reported.
- An existing file does not change, and its language is not requested again.
- The subtitles of a fragment start at zero and end within its duration.
- A list that stops because of the limits of YouTube continues later without requesting the files already saved.
- After changing the option and going back to "Video", every control has its previous value.
- The SRT files can be added to a video in MediaTrack Forge.

## Tests

- **Unit:** plan without audio or video, names, existing files, results and reasons, limits with a simulated clock, stopped list, cancellation, archive without changes, clipping, text without cues, and the state of the controls in the window.
- **Integration**, with the real yt-dlp and FFmpeg and a local server: two languages, one that answers 429 once or always, a fragment, and the check that the server receives no request for video or audio.
- Ruff, mypy, pytest and OpenSpec validation. The tests of the window run on Windows in CI.
- **Manual, on Windows, before the merge of the implementation:** appearance of the option and the disabled controls, also at the minimum size of the window; two real languages of a video already in the archive; the same download again; and adding one of the files to a video in MediaTrack Forge. The limits of YouTube will not be provoked on purpose.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
