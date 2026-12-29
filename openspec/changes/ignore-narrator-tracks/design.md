## Verified

In the code of yt-dlp 2026.12.12:

- In a direct format, if the name of the track contains "descriptive", the language gets the suffix `-desc`, such as `en-desc` or `es-ES-desc`, and the lowest preference (-10). The name is also the beginning of `format_note`.
- In an HLS audio format, the name of the track is in `format_note`, and the language is the one of the manifest, without that suffix. A narrator track could therefore only be recognized by its name.

With synthetic metadata and the selection of version 0.4.2, a normal track of 128 kbps and a narrator one of 129 kbps:

| Language of the tracks | Requested | Selected |
|---|---|---|
| `en` and `en-desc` | English | Narrator |
| `en-US` and `en-US-desc` | English (United States) | Narrator |
| `es-419` and `es-419-desc` | Spanish (Latin America) | Narrator |
| `es-ES` and `es-ES-desc` | Spanish (Spain) | Normal, because this region is compared exactly |
| Any of them | Original and Automatic | Normal, because of the preference of the extractor |

If the narrator track is the only one, English, Original and Automatic select it.

Not verified, because no request was made to YouTube: whether a real video has a narrator track with a higher bitrate, and the names that YouTube uses.

## Decisions

### The only track of the language

| Option | For | Against |
|---|---|---|
| **The language is missing (proposed)** | It is what "ignored" means, and it is predictable: with the option on, there is never a narrator | A video can be omitted although it has audio in that language |
| It is used if there is no other one | No video is lost | The user can get a narrator with the option on, and has to listen to the file to know it |

The explanation reduces the cost of the first one: it says which option to turn off.

### When the option is mentioned

Only if turning it off would really give that audio, with the same request, content and quality. Looking only at whether the language has a narrator track fails with "Audio only": a narrator track in E-AC-3 would not be saved either, and a normal track in E-AC-3 does not prevent the language from being missing because its AAC narrator track was ignored.

If French is requested and all the tracks are of an English narrator, turning the option off does not give French, so with "Skip video" it is not suggested. With "Use original/default" it is, because the original audio would be used.

### How it is recognized

A track is a narrator one if the last part of its language, separated by hyphens, is `desc`, or if its `format_note` has the complete word `descriptive`. Both without distinguishing case. Two signs are needed because of the HLS formats. If yt-dlp changes both, the application selects as today.

### When it is ignored

Before any other rule: language, original marker, format, preference of the extractor, compressed dynamic range, codec and bitrate. In this way, a narrator track without DRC is not preferred to a normal one with it, and no rule needs an exception.

With the option off, there is no special rule, so the bitrate does not always decide:

- Original and Automatic follow the preference of the extractor, which is the lowest one for a narrator track. The normal track is selected, also if its bitrate is lower.
- A narrator track without DRC goes before a normal one with DRC, as any other track.

The alternative, comparing only the bitrate with the narrator tracks, would need an exception in both rules, and Original could give a track that is not the original.

### Names and archive

The label of the track does not change, so a file of a direct format is named `[id].en-desc.m4a`, and the user can see what it is. With the option on, the ignored tracks do not count to decide if a name needs an ending.

The archive does not record the option, as it does not record other variants. Recording it would change its format for a case without known videos.

A narrator track recognized only by its name has the same label as the normal one. With the option off, the normal track can then have an ending that it does not have with the option on. An existing file is never overwritten.

## Notes for the implementation

- Remove the ignored tracks once, from the formats that `resolve_tracks`, `resolve_audio_files`, `select_audio`, `same_audio_with_any_quality` and `missing_audio_reason` receive, and not in each rule. For the explanations, repeat the same selection with all the tracks: if it gives one, the setting is the cause.
- With the option off, compare the language without the `-desc` part, so that `es-ES-desc` satisfies Spanish (Spain). A label that is only `desc` has no language.
- `engine.py` also calls `select_audio` for the data of the original audio of the report.
- The control is a switch, as the one of `update-application-from-github`. The minimum height of the window has to grow so that every option is visible.

## Relation with the other Changes

This Change adds requirements with new names and modifies "Missing audio explanation", which no other active Change modifies, so it can be archived in any order. "Narrator tracks" mentions the rule that `avoid-compressed-dynamic-range` adds to `audio-selection`. `update-application-from-github` adds another setting to the same window, in another requirement.
