## Verified

In the code of #89:

- The entry of a whole video is `youtube <id>` and the one of a fragment `youtube <id> <range>`. They are compared complete, so both can be in one file without blocking each other.
- Only the application reads these files. yt-dlp does not receive them.
- Each file is replaced completely or not at all.

## Decisions

### A new name for the videos

| Option | For | Against |
|---|---|---|
| **`.ytsd-video.txt` (proposed)** | The three names follow one rule and say what they have | An earlier version does not read it |
| Keep `.ytsd-archive.txt` and add the fragments | Earlier versions still recognize the whole videos | The name does not say that it is only for videos, next to the ones of audio and subtitles |

### Joining the old files

The old files are always read together with the new one, so nothing depends on the joining. It happens when something new is recorded: first the new file is saved with every entry, and then the old ones are deleted. If the work stops in between, the entries are in both places, which does no harm.

Alternatives:

- Leaving the old files forever: to download something again, the user would have to look for its line in up to three files.
- Joining them at the start of a session: it changes files even if nothing is downloaded.

An old file that cannot be read, for example because of its encoding, is an error as today, and it is not deleted.

### Archive of subtitles

It follows the one of audio, so that the user learns one rule:

- **By requested language.** "Spanish (any region)" is recorded as such, because that is what is known before inspecting the video. It is what allows skipping a list without requests.
- **Automatic subtitles are recorded too.** The consequence is that a published subtitle that appears later is not requested. To replace an automatic one, the user removes the line and moves the file. Alternative: not recording them. Then every repetition would inspect those videos again.
- **A file without a record is respected but not recorded,** because the application does not know its origin. It includes the SRT files saved by a test version without this archive. Their videos are inspected again in each repetition, but the subtitle is not requested. If such a file is deleted, it is downloaded once and recorded.

### Embedded subtitles

Downloading a video does not record its subtitles. If it did, the user could not get the separate files later, which is the main use of "Subtitles only".

## Notes for the implementation

- If an old file could not be deleted, removing a line only from `.ytsd-video.txt` does not allow a new download. "Download something again" in `docs/usage.md` has to say it.
- When two requested languages give the same subtitle, today only the first one is kept. Both have to be recorded.
- Each subtitle is recorded when it is published, so a later failure or a cancellation does not lose it.
- A subtitle already archived does not count as delivered by YouTube when deciding if a list stops because of the limit.
- The archives of audio and subtitles have the same form, so they can share the code.

## Relation with the other Changes

`choose-audio-quality` changes the entries of `.ytsd-audio.txt`, and this Change does not. The two do not modify the same requirements, so they can be archived in any order.

## Implementation notes

- If an archived language and a new one select the same subtitle, the new request downloads it unless its file is in the folder, as audio does.
- A fragment without an end is recorded with `inf` (`90-inf`).
