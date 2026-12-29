## Why

The files that record what was already downloaded to a folder do not follow one rule ([#92](https://github.com/ipeidro-source/youtube-smart-downloader/issues/92)): whole videos use `.ytsd-archive.txt`, fragments `.ytsd-clips.txt`, audio `.ytsd-audio.txt` with both, and subtitles have none.

Because of that, a deleted video or audio is not downloaded again, but a deleted SRT file is.

## Decided by the owner

- Whole videos and fragments share one file, as audio does.
- Subtitles have a file too and work like the rest: a deleted SRT file is reported as already archived. This replaces what `download-subtitles-only` approved.

## What Changes

- **Video:** `.ytsd-video.txt` for whole videos and fragments. A fragment still does not block the whole video or another fragment, nor the reverse.
- **Subtitles:** `.ytsd-subtitles.txt`. A subtitle that was saved is not requested again to the same folder, also if its file was moved or deleted.
- **Lists of subtitles:** a repeated list no longer inspects the videos whose languages are all recorded, so YouTube receives fewer requests.
- **Audio:** `.ytsd-audio.txt` does not change.
- **Archive that cannot be written:** a published video counts as downloaded, with a warning. Today it counts as failed, and repeating it downloads it again and fails because the file exists. Audio already works like this.
- **Earlier records:** still valid. The two old files of videos are joined in the new one.

## Proposals for the owner

Approving this Change approves them. The alternatives are in `design.md`.

| Subject | Proposal |
|---|---|
| Names | `.ytsd-video.txt`, `.ytsd-audio.txt` and `.ytsd-subtitles.txt` |
| What a subtitle entry records | The video or range and the language as it was requested, like audio |
| Automatic subtitles | Recorded like the published ones |
| SRT file in the folder without a record | Not changed, not requested and not recorded, like audio |
| Old files of videos | Joined in the new one the next time that a video is recorded, and then deleted |

## Capabilities

### Modified Capabilities

- output-management: one archive file for each kind of content, and the files of earlier versions.
- subtitle-files: an archive of subtitles decides what is needed, instead of the file in the folder.
- media-segments: fragments of any content are archived independently.
- download-execution: where the repetition of a list with only audio or subtitles is described.

## Impact

- `storage.py`, `engine.py`, `app.py` for the summary, and their tests. No new dependencies or settings.
- The session report gains the result "archived" for a subtitle file.
- `docs/product-requirements.md` changes together with this proposal. The implementation updates `docs/usage.md`, `docs/UNINSTALL.md`, `docs/status.md`, `docs/architecture.md` and, if it mentions these files, `docs/PRIVACY.md`.
- Version 0.4.1 and earlier do not read `.ytsd-video.txt`. After going back to one of them, a recorded video is requested again; if its file is still there, it is not overwritten.

## Out of Scope

- An option to download something again without editing the archive.
- Recording the quality, the container or the languages of a video.
- Checking that the files still exist, and an interface to edit the archives.
- Recording the subtitles embedded in a video.

## Constraints

- No entry is lost if the joining is interrupted at any point.
- Video, audio and subtitles never block each other.
- An existing media, audio or subtitle file is never overwritten.
- Only the old archive files of the application are deleted, and only after their entries are saved.

## Acceptance Criteria

- A whole video and two fragments of it can be downloaded to one folder, in any order, and the three are in `.ytsd-video.txt`.
- With the old files, what they record is reported as archived. After a new video, there is only one file with every entry.
- Stopping between saving the new file and deleting the old ones loses nothing.
- After saving an SRT file and deleting it, the repetition reports it as archived and requests no subtitle.
- Adding a language only requests that one.
- A list whose subtitles are all recorded makes no request.
- The video, the audio and the subtitles of the same source can be downloaded to one folder, in any order.
- An SRT file without a record does not change.

## Tests

- **Unit:** entries of whole videos and fragments, each old file alone and both, interrupted joining, an old file that cannot be deleted or read, an archive that cannot be written, archive of subtitles by language and range, two requests with one file, automatic subtitles, existing files, cancellation, results and summary.
- **Integration**, with the real yt-dlp and FFmpeg and a local server: video, audio and subtitles of one source in one folder, and a repeated list of subtitles without requests.
- Ruff, mypy, pytest and OpenSpec validation.
- **Manual, on Windows:** a folder with the files of version 0.4.1, and an SRT file deleted and requested again, together with the check of `choose-audio-quality`.

## Definition of Done

Code, tests and this Change independently reviewed, `CI result` green and the manual check accepted by the owner. Consolidating the deltas and archiving the Change happen after acceptance.
