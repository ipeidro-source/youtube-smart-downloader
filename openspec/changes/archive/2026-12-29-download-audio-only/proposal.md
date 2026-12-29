## Why

Every download needs a video stream today. For music, talks or podcasts, the user only wants the sound, and the video costs time, data and disk space ([#48](https://github.com/ipeidro-source/youtube-smart-downloader/issues/48)).

## What Changes

- **What to download:** adds "Audio only" to the option that `download-subtitles-only` introduces. That Change is implemented first.
- **Audio only:** the application saves one file for each selected audio language, for the same sources and with the same policy for missing audio as today. It never requests video.
- **Format:** the audio is copied as YouTube delivers it, without converting it. The file is `.m4a` for AAC or `.opus` for Opus.
- **Names:** the same as for the video, plus the language: `Title [id].es-419.m4a`.
- **Archive:** a separate one for each folder, by language.

## Decision for the owner: AAC or the highest bitrate

YouTube usually offers each language in AAC and in Opus.

| Option | Result | For | Against |
|---|---|---|---|
| **A. AAC if it exists, otherwise Opus (proposed)** | Usually `.m4a` | It opens in more players, phones and cars. The format is predictable | It can choose a track with a lower bitrate |
| B. Highest bitrate, the current rule | Often `.opus` | The same rule as for the video | More devices do not open it. The format can change from one video to another |

The Specification describes option A. With option B, only the scenarios of the requirement "Audio format" change.

## Other proposals for the owner

They are not decided yet either. Approving this Change approves them. The reasons and the alternatives are in `design.md`.

| Subject | Proposal |
|---|---|
| Several languages | One file for each one |
| MP3 and other conversions | Not offered |
| Archive | Separate from the one of videos, by language. It avoids inspecting again a video that is complete |
| Audio file that already exists | Not overwritten and not downloaded; it is reported and the work continues |
| Fragments | Supported |
| Controls that do not apply | Disabled, with their value: subtitles, quality, format and "Set default" |

## Capabilities

### New Capabilities

- audio-files: download only the audio of a source, one file for each language.

### Modified Capabilities

- audio-selection: with only the audio, the format is compared before the bitrate.
- media-container: the validation and the labels of the tracks apply when the video is downloaded.

The option in the window is described in `audio-files`, because `desktop-interface` already admits more contents after `download-subtitles-only`.

## Impact

- `app.py`, `core.py`, `engine.py`, `storage.py` and their tests. No new dependencies, settings or waits.
- One more file in the destination folder, `.ytsd-audio.txt`, only if audio is downloaded. The existing archives do not change.
- The session report gains fields for the result of each audio file. The existing fields do not change.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md`, `docs/status.md`, `docs/architecture.md`, `docs/UNINSTALL.md`, which lists the archive files, and, if they mention only videos, `README.md` and `docs/PRIVACY.md`.

## Out of Scope

- MP3, or any conversion between audio formats.
- Music tags, cover art, chapters and any editing of the audio.
- One file with several audio tracks.
- Adding audio to an existing video.
- Extracting the audio of a video already downloaded, or from formats that combine video and audio.
- A setting for the audio format.

## Constraints

- No video is requested and the audio is never converted.
- An existing file is never overwritten, also if it appears during the download.
- Downloading the audio never prevents downloading the video, nor the reverse.
- The language in the file and in its name comes from the metadata of YouTube, as today.
- Nothing changes when "Video" or "Subtitles only" is selected.

## Acceptance Criteria

- With one language, one file with the original codec is saved and no video is requested.
- With two languages, two files are saved. A language that is missing is reported.
- With AAC and Opus available, the file is `.m4a`. With only Opus, it is `.opus`.
- The video can be downloaded after the audio to the same folder, and the audio after the video.
- Repeating a list makes no request for the videos whose selected languages are all archived. The others are inspected again, but no audio already obtained is downloaded again. Adding a language only downloads that one.
- An existing file does not change.
- A fragment has the requested duration, with the current tolerance.
- A download that was interrupted continues where possible, as in a whole video.

## Tests

- **Unit:** choice of the codec and the bitrate, repeated tracks, names, archive by language, results and reasons, fallback, limits, cancellation, and the state of the controls in the window.
- **Integration**, with the real yt-dlp and FFmpeg and a local server: AAC and Opus, two languages, one that fails, fragments, resumption, a lost part, the video after the audio and the reverse, and the check that the server receives no request for video.
- Ruff, mypy, pytest and OpenSpec validation. The tests of the window run on Windows in CI.
- **Manual, on Windows, before the merge of the implementation:** the option and the disabled controls; a real video with two audio languages; a fragment; playing the files in the usual player and on a phone; and then downloading the video to the same folder. An `.opus` file is only checked by hand if a real video without AAC is found; the integration tests cover it.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
