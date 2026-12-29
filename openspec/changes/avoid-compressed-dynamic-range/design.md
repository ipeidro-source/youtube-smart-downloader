## Verified

- In yt-dlp 2026.12.12, a direct format whose data say `isDrc` gets the identifier `<itag>-drc`, the text `DRC` in its description and half a point less of `quality`. The three come from the same field.
- When several formats have the same identifier, for example one for each language, yt-dlp adds a number: `251-drc-0`, `251-drc-1`.
- yt-dlp does not look for this mark in the formats of a DASH or HLS manifest.
- With synthetic metadata and the code of version 0.4.2, `140-drc` (130 kbps) is selected instead of `140` (128 kbps), and `251-drc` (141 kbps) instead of `251` (140 kbps): for a language, Original and Automatic, in a video and with "Audio only".

Not verified, because no request was made to YouTube: whether a real track with DRC has a higher bitrate than the normal one.

## Decisions

### Before the codec and the bitrate

| Option | For | Against |
|---|---|---|
| **Before the preferred codec (proposed)** | It is what #94 asks. DRC changes the sound, and both formats are already supported | "Most compatible" can give Opus if the only AAC track has DRC |
| After the preferred codec | "Most compatible" always gives AAC if there is any | It keeps a track with a different sound although there is a normal one |
| Use the `quality` of yt-dlp | Nothing to recognize | It also orders other things, so it would change the selection of videos without DRC |

### How it is recognized

A track has DRC if one of the parts of its `format_id`, separated by hyphens, is `drc`, or if one of the elements of its `format_note`, separated by commas, is `DRC`. Both without distinguishing case, and always the complete part. Two signs are accepted because the application already depends on texts of yt-dlp that can change. If both change, the application selects as today.

Other marks, such as `DAMAGED`, are not part of this Change.

### Names of the files

The name without ending belongs to the best track of its language and format, and a specific language always selects that one. Both use the same comparison, so the new rule has to be in it. Otherwise, the normal track that Spanish selects would be named `automatic` because one with DRC has a higher bitrate.

The names can only change in videos with a track marked as DRC. A file saved by an earlier version keeps its name. If it has the name that the new selection needs and its request is not archived, the current rule applies: it is not overwritten, and the log and the report say that it was already there.

## Notes for the implementation

- Add the rule to `_audio_quality_key`, before the preferred codec. `select_audio` and `_name_ending` already use it, and `select_audio` applies the other rules before.
- `_audio_identity` includes the identifier of the format, so partial work of the other track is not mixed.

## Relation with the other Changes

`discard-unusable-downloaded-media` modifies another requirement of `audio-files`, and `update-application-from-github` does not modify `audio-selection` or `audio-files`. They can be archived in any order.
