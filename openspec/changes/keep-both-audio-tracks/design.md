## Verified

- In the code of #99: `resolve_audio_files` groups the requests by language label. The second track is discarded and its request is added to the first file.
- In the code of #99: two languages, such as "Spanish (any region)" and "Spanish (Spain)", always select the same track if the label is the same, because they compare the tracks with the same rule. A conflict needs Original or Automatic, which also look at the marker and at the preference of the extractor.
- In yt-dlp 2026.12.12: a direct (HTTPS) format gets its preference from its own audio track: 10 if the name of the track says that it is original. A DASH or HLS format gets it from its language, together with the text `(original)`.
- In the code of #99: only that text, or a note that is exactly `original`, is recognized as the original marker. The note of a direct format, such as `Spanish original (default), medium`, is not.
- With the real extractor of yt-dlp and synthetic data, without network:
  - Two direct AAC tracks in Spanish, one original and a better one that is not, give the conflict of #100.
  - One original recording offered directly and by DASH makes Spanish and Original select a different copy. If the preference 10 is also recognized as the marker, the three requests select the same one.
- The naming rule was simulated with the selection of #99 on 100,000 synthetic videos, with both qualities and six requests: each track always had one name, and no name was shared by two tracks.

Not verified, because no request was made to YouTube: whether some real video has any of these two cases.

## Decisions

### The name depends on the track

| Option | For | Against |
|---|---|---|
| **The name depends on the tracks of the video (proposed)** | The same track always has the same name, in any order and session. The archive and the folder do not have to be read to decide it | A single file can have an ending, if the video has a better track with that language and format |
| The ending is added only if both are requested together | A single file never has an ending | Original today and Spanish tomorrow would have the same name, and the second one would not be saved |
| The ending is added if the name already exists in the folder | It saves both in different sessions | It cannot know which track the existing file has, so it could save the same audio twice, and the name would depend on the order |

The track without an ending is the one with the highest bitrate of its language and format. A specific language always selects that one, so its file never has an ending.

### Original marker

| Option | For | Against |
|---|---|---|
| **Recognize the preference of yt-dlp for original tracks (proposed)** | One recording gives one file. Original is right in more videos, and is reported as verified | It also affects the videos. It depends on a value of yt-dlp; if it changes, the application works as today |
| Accept two files with the same audio | A smaller Change | Without this Change there is only one file, so it would be worse in that case |
| Consider equal the tracks with the same language and preference | It does not affect the videos | It would discard a track that a request selected, which is the problem of #100 |

A duplicate is still possible if yt-dlp gives different preferences to two copies of one recording. The application cannot know it without comparing the audio.

### Text of the ending

"Default" already means another thing: "Default audio" is the track that a video plays first. `original` is the name of the request in the list of languages, "Original / default". It does not claim that the track is verified: the log and the report say it, as today.

Original and Automatic can select the same track. It has to have only one name, so `original` goes first, also if only Automatic was requested.

### Different formats

`es.m4a` and `es.opus` are different names, and `choose-audio-quality` already relies on that to keep the files of the two qualities. An ending there would give two names to the same track, one for each quality. The log and the report say what each file is.

### Archive

The entries do not change. "Audio only" is not in any published version, so there are no records to correct.

## Notes for the implementation

- Group the requests by track, not by label.
- The ending needs all the tracks of the video in a supported format, not only the selected ones. Compare them with the same key as `select_audio`.
- The preference of yt-dlp for original tracks (10) is a named constant.
- `test_requests_with_the_same_label_give_one_file` describes the previous behavior and changes.

## Relation with the other Changes

`choose-audio-quality` modifies the requirements "Audio only controls", "Audio format" and "Existing audio and archive" of `audio-files`. This Change modifies "Audio only" and "Audio file", and in `audio-selection` it only adds a requirement with a new name. No requirement is in both, so they can be archived in any order.
