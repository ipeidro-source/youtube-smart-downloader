## Why

"Audio only" always prefers AAC, because more devices play it. A user who prefers the best audio that YouTube offers cannot choose it, and the option "Maximum quality" is disabled in that mode ([#93](https://github.com/ipeidro-source/youtube-smart-downloader/issues/93)). In a video, the track with the highest bitrate is always used, without a choice either.

## Decided by the owner

- One option "Quality" in the main window. Its values depend on what to download.
- With "Audio only", the quality of the audio is chosen there.
- The quality of the audio of the videos is an advanced setting. Its default is the current behavior.
- With "Subtitles only", it does not apply.

## What Changes

| What to download | "Quality" in the main window |
|---|---|
| Video | Best available, 1080p, 720p, 480p, as today |
| Audio only | "Most compatible (M4A)", by default and as today, or "Best quality" |
| Subtitles only | Disabled |

- **Advanced settings:** "Audio in videos", with "Best quality", by default and as today, or "Most compatible (AAC)".
- **"Best quality"** saves the track with the highest bitrate, in Opus or in AAC, without converting it.
- **Archive of audio:** it distinguishes the two qualities, so the other one can be downloaded later to the same folder.

## Main decision for the owner: what "Best quality" means

| Option | Result | For | Against |
|---|---|---|---|
| **A. Highest bitrate (proposed)** | Opus or AAC, depending on the video | The same rule as in videos today, easy to explain and to check in the log | In some videos it is the same M4A as "Most compatible" |
| B. Opus first, and then the highest bitrate | Opus whenever it exists | Opus is more efficient: with a similar bitrate it usually sounds better | It could choose a very low Opus instead of a good AAC, so it needs another rule for that. It would differ from the videos |

The Specification describes option A. With option B, the requirement "Audio format" changes.

## Other proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| Texts | The ones of this document |
| Memory | Each quality is remembered between sessions, unlike what to download |
| M4A already archived and then "Best quality" | It is downloaded if the track is different. The M4A does not change |
| Both qualities give the same track | It is not downloaded again |
| Video already archived and the advanced setting changed | It is not downloaded again, as with any other quality of the video |

## Capabilities

### Modified Capabilities

- desktop-interface: the option "Quality", the new advanced setting and their preferences.
- audio-files: the format depends on the selected quality, and the archive distinguishes it.
- audio-selection: the audio of the videos has a configurable quality.

## Impact

- `app.py`, `advanced_view.py`, `core.py`, `engine.py`, `settings.py`, `storage.py` and their tests. No new dependencies.
- Two more preferences in the settings file. Earlier settings are read without losing any.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md`, `docs/status.md` and, if they mention it, `README.md` and `docs/architecture.md`.

## Out of Scope

- MP3 and any other conversion.
- A list of bitrates, or a bitrate as a number in the options.
- A different quality for each language.
- Codecs other than AAC and Opus with "Audio only".

## Constraints

- The audio of "Audio only" is never converted.
- A requested language is never replaced by another one to get a better format.
- With the default values, the same tracks as before are downloaded.
- An existing file is never overwritten.

## Acceptance Criteria

- With the default values, the selected tracks do not change, in videos and with "Audio only".
- With "Best quality" and AAC and Opus available, the file has the track with the highest bitrate and its original codec.
- With "Most compatible (AAC)", a video has the AAC track of each language that offers one, and no language is lost.
- Changing what to download and going back keeps the value of each choice, and so does a restart.
- With an archived M4A, "Best quality" downloads the Opus track if it has a higher bitrate, and both files remain. Repeating any of the two downloads nothing.
- If "Best quality" gives the same M4A that is archived, nothing is downloaded.
- The entries that already exist in `.ytsd-audio.txt` are still valid.
- Settings of an earlier version keep every preference.

## Tests

- **Unit:** selection with each quality, languages, Original and Automatic, ties, archive by quality, same track with both, entries without quality, settings, and the values and state of the option in the window.
- **Integration**, with the real yt-dlp and FFmpeg and a local server: both qualities of one source in one folder, a repeated list without requests, and a video with "Most compatible (AAC)".
- Ruff, mypy, pytest and OpenSpec validation. The tests of the window run on Windows in CI.
- **Manual, on Windows, before the merge of the implementation:** appearance of the option in the three modes and of the advanced settings, also at the minimum size of the windows; and one real video with both qualities of the audio.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
