## Why

YouTube can offer a track with audio description, in which a narrator tells what happens on screen. The application takes its mark, as in `en-desc`, for a region of the language. If its bitrate is higher than the one of the normal track, it is selected, and the user gets a narrator without asking for it ([#110](https://github.com/ipeidro-source/youtube-smart-downloader/issues/110)).

It was reproduced with synthetic metadata. No real video with this problem is known.

## Decided by the owner

- It is solved in version 0.5.0, with an option that ignores the narrator tracks. It is on by default and is in the advanced settings.
- On: those tracks are ignored.
- Off: they are like any other track, so one of them is downloaded if it has a higher bitrate with "Best quality".

## What Changes

| Tracks of the requested language | Today | Option on | Option off |
|---|---|---|---|
| Normal of 128 kbps and narrator of 129 kbps, with "Best quality" | Narrator | Normal | Narrator |
| Only narrator | Narrator | **The language is missing** | Narrator |

- The option is "Ignore narrator tracks". It applies to the videos and to "Audio only", for any request: a language with or without region, Original and Automatic.
- If a language is missing, and turning the option off would give it, the application says so.

## Proposals for the owner

Approving this Change approves them. The reasons are in `design.md`.

| Subject | Proposal |
|---|---|
| **The only track of the language has a narrator** | With the option on, the language is missing, as "ignored" literally means. With "Skip video", a video without any other requested language is not downloaded |
| **Option off: the bitrate does not always decide** | With Original and Automatic, the normal track is still selected although the narrator one has a higher bitrate, because the preference of the extractor goes first. And a narrator track is selected before a normal one with a compressed dynamic range (DRC) |
| Text | "Ignore narrator tracks", under "Audio in videos", with the note "Audio description of what happens on screen" |
| Existing preferences | The option is on after updating, also for who already used the application |
| Option off and region | A narrator track in Spanish from Spain is valid for "Spanish (Spain)". Today it is not, although the ones of other regions are |
| Audio already downloaded | It is not downloaded again after changing the option. To get the other track, use another folder |

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- audio-selection: what a narrator track is, when it is ignored and how it is explained.
- desktop-interface: the new advanced setting.

## Impact

- `core.py`, `engine.py`, `app.py`, `advanced_view.py`, `settings.py` and their tests. One more preference in the settings file. No new dependencies or report fields.
- `docs/product-requirements.md` (FR-27, AC-34 and AC-35) changes together with this proposal. The implementation updates `docs/usage.md`, `docs/architecture.md` and `docs/status.md`.
- It is implemented after `avoid-compressed-dynamic-range` and `update-application-from-github`, because they change the same code.

## Out of Scope

- Preferring the narrator tracks, or downloading both.
- Detecting a narrator in the sound, or in a track that yt-dlp does not describe that way.
- Subtitles that describe sounds.
- Replacing audio already downloaded.

## Constraints

- A requested language is never replaced by another one to avoid a narrator, except by the missing-audio policy that the user chose.
- If the video has no narrator tracks, nothing changes.
- The texts do not include media URLs or private paths.

## Acceptance Criteria

- With the option on, a narrator track is never downloaded, in a video or with "Audio only", for a language with or without region, Original, Automatic and the fallback, with both qualities.
- With the option off, the two rows of the table give the narrator track, and Original and Automatic the normal one if there is any.
- A language that is missing for this reason is explained in the log or in the reason of the omitted video. The option is never suggested if turning it off would not help.
- Settings of an earlier version keep every preference, with the option on.
- Changing the option in the window follows the same rules as the other advanced settings.

## Tests

- **Unit**, with synthetic metadata: the table, for each kind of request, both qualities, a video and "Audio only"; the order with a track with compressed dynamic range; the two marks, and texts that only contain those letters inside another word; the only track of the language, with "Skip video" and with "Use original/default"; a video in which all the tracks have a narrator, requesting its language and another one, with both policies; the explanations, also with "Audio only" when the normal track, the narrator one or both have a format that is not supported; the names of the files; an archived language; and the setting: default, saved, cancelled, restored, missing and invalid.
- Ruff, mypy, pytest and OpenSpec validation. The tests of the window run on Windows in CI.
- **Integration:** none. The arguments of yt-dlp do not change.
- **Manual, on Windows, before the merge of the implementation:** the new option in the advanced settings, also at the minimum size of the window. It can be done together with the one of `update-application-from-github`. The selection is not checked with YouTube, because no real video is known.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
