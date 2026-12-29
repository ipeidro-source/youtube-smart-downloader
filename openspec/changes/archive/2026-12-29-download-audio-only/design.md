## Verified

With yt-dlp 2026.12.12, FFmpeg on Linux, a local server and synthetic audio of 30 seconds:

| Case | Result |
|---|---|
| One AAC format, whole | Only that file is requested. Copied to `.m4a`: one AAC stream, 30.02 seconds, language `spa` |
| The same, from 10 to 20 seconds | 10.02 seconds |
| One Opus format, whole | Copied from WebM to `.opus` (Ogg): one Opus stream, 30.03 seconds, language `spa` |
| The same, from 10 to 20 seconds | 10.01 seconds |
| Opus copied to `.m4a` | FFmpeg rejects it |

In the code: audio tracks are already selected independently of the video. The recovery of partial files, the detection of lost parts and the discarding of failed fragments work with any format.

Not verified: how often YouTube offers only one of the two codecs, and how the files behave in specific phones or cars.

## Decisions

### AAC first

Proposed, and decided by the owner. The user of this application should not have to know what Opus is. At the usual bitrates of YouTube, the expected difference in quality is small, while a file that does not open is a clear failure.

The codec is compared just before the bitrate, and after the language, the original marker and the preference of the extractor. A different language is never chosen to get AAC.

Tracks with another codec, such as E-AC-3, are discarded before choosing, whatever their bitrate. If a language has no other track, it counts as missing, so the policy for missing audio decides. YouTube offers it in addition to the others, so a third kind of file is not justified.

A setting to choose the format was rejected: it asks a technical question to a user who only wants to listen.

### No MP3

It needs a conversion that loses quality and takes time, and it would start the way to a general converter, which is outside the product.

### One file for each language

Many players of audio do not let the user change the track. The alternative, one file with several tracks, would also need a default one. For the same reason, "Set default" is disabled: every file has only one track.

### Archive

The archive of videos does not distinguish what was downloaded, so sharing it would block the video after the audio. The options are:

- **Separate archive, by language (proposed).** A list of podcasts is repeated often, and the files are moved to a phone or deleted after listening to them. With the archive, they are not downloaded again and YouTube receives no request for them.
- **Only the files in the folder, as in subtitles.** Simpler, but every repetition inspects each video and downloads again the files that were moved.

Subtitles have no archive because their main use is to recover a missing file; see `download-subtitles-only`.

It records the language as the user requested it, such as "Spanish (any region)", because that is what is known before inspecting the video. If two requests give the same track, there is one file and both are recorded. The original audio used as fallback is recorded as original, so the missing language is looked for again the next time. That costs one inspection of the video, without downloading the original audio twice.

A file that was already in the folder is not recorded, because the application does not know its origin.

### Failures

Each language is downloaded, validated and published before the next one, so a failure does not lose the finished ones. A block by YouTube is handled as in a video, and it stops the list.

### Metadata

The file only gets its language code. In a video, the full label is the title of the track, but players show the title of an audio file as the name of the song. The region is in the file name.

## Notes for the implementation

- FFmpeg copies the downloaded file to its final container, also when it is already M4A: YouTube delivers fragmented files.
- The progress of a video with several languages must not go back when the next one starts.
- The work folder needs an identity different from the one of the video, so that their partial files are never mixed.

## Implementation notes

- If the track marked as original only has an unsupported codec, "Original" counts as missing. Another language does not replace it.
- If two requests give the same file and only one of them is archived, the file is downloaded unless it is in the folder, because the archive does not say which track was obtained.
- An archived language that the video no longer offers counts as archived, not as missing.
- The owner accepted the manual check without playing the files on a phone.
