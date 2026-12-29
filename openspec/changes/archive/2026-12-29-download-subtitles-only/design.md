## Verified

- In the code: each subtitle is already downloaded in its own yt-dlp run with `--skip-download`, from the inspected metadata. Clipping and moving the text for a fragment is a separate pure function.
- In #47, with yt-dlp 2026.12.12: that run requests the subtitle and never the media.
- With a sketch of the main window on Linux: a new row for the option fits in the minimum size, 780x660. The space comes from the log.

Not verified: the appearance on Windows, and the result in MediaTrack Forge.

## Decisions

### The option

One row below the source, "What to download", with one button for each choice. It is visible without opening a list, and it is close to the source because both define the request. The advanced settings were rejected: this choice changes the result completely.

Proposals:

- **Disabled controls:** with "Subtitles only", the audio languages, the quality and the format are disabled and keep their values. Hiding them would move the rest of the window. Leaving them enabled would suggest that they have an effect.
- **Always "Video" at startup:** video is the usual case, and a remembered "Subtitles only" could go unnoticed the next day. Alternative: remember it like the other preferences.

The advanced settings stay available. "If no requested audio" has no effect with "Subtitles only", because no audio is selected.

### No archive

Proposal: the archive of videos is neither read nor changed, and there is no archive of subtitles. The main use is getting a subtitle that is missing for a video already downloaded, so what matters is whether the file is in the folder.

The consequence is that repeating a list inspects every video again, with its pause, although it only requests the missing subtitles. The name of a file needs the title and the language label of the video, so it is not known before inspecting it. Alternative: a separate archive of subtitles. It would avoid those requests, but a deleted file could not be recovered without editing it.

### Existing files

Proposal: the file is not overwritten, and it is checked before requesting the subtitle. The language is reported as already in the folder and the others continue. In a video download the same case is a failure, because nothing else can be saved; here, stopping would prevent getting the other languages.

The application does not check who created the file or its content. The name does not say whether the subtitle is published or automatic; the log and the report do. To replace an automatic subtitle, the user moves the file first.

### Names

The language in the name is the label of the caption, not the requested one: "Spanish (any region)" can give `es-419`. Several players load a subtitle whose name starts like the one of the video. It is always present, also with one language, so a second language never collides with the first one.

### Failures and limits

Each file is published when it is ready, so a later failure or a cancellation does not lose it. Nothing has to be resumed, so the work folder is always deleted.

A conversion failure affects only its language. In a video download it makes the video fail, because the file would lack a track.

After a persistent HTTP 429, the other languages of the video are requested once, as today. Proposal: if YouTube did not deliver any subtitle of that video, it is a persistent block and the list stops. Every other request of the list would be of the same kind, and it can extend the block. If another language was delivered, the list continues, because the limit does not affect everything. Alternative: always continue, as in a video download, with one wait for each video.

### A new capability

The behavior is in its own Specification, `subtitle-files`, instead of adding exceptions to the existing ones. Those only change where they would contradict it. `download-audio-only` does the same, so the two Changes do not modify the same requirements and can be archived in any order.

## Notes for the implementation

- The window sends the choice to the engine as one more value of the preferences of the session, but the settings file does not store it.
- `publish_file` already fails instead of overwriting. If the file appears between the check and the publication, the language is also reported as already in the folder.
- A text without cues produces an empty file. It is not published, and the reason says so.

## Implementation notes

- yt-dlp tests some formats by requesting a part of them, even with `--skip-download`. The inspection for "Subtitles only" and every subtitle request use `--no-check-formats`, so that no media is requested.
- The text of a cue after a blank line was lost when a fragment was clipped, also in a video download. Now only the times of the next cue end it.
- After the manual check, the owner asked for an archive of subtitles that works like the others. It replaces the decision "No archive" and is defined in [#92](https://github.com/ipeidro-source/youtube-smart-downloader/issues/92).
