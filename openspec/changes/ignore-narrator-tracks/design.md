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

If the narrator track is the only one, English, Original and Automatic select it. So #110 is wrong when it says that the requests with a region are not affected.

Not verified, because no request was made to YouTube: whether a real video has a narrator track with a higher bitrate, and the names that YouTube uses.

## Decisions

### The only track of the language

| Option | For | Against |
|---|---|---|
| **The language is missing (proposed)** | It is what "ignored" means, and it is predictable: with the option on, there is never a narrator | A video can be omitted although it has audio in that language |
| It is used if there is no other one | No video is lost | The user can get a narrator with the option on, and has to listen to the file to know it |

The explanation reduces the cost of the first one: it says that the language only has a narrator and which option to turn off.

### How it is recognized

A track is a narrator one if the last part of its language, separated by hyphens, is `desc`, or if its `format_note` has the complete word `descriptive`. Both without distinguishing case. Two signs are needed because of the HLS formats. If yt-dlp changes both, the application selects as today.

### When it is ignored

Before any other rule: language, original marker, format, preference of the extractor, compressed dynamic range, codec and bitrate. In this way, a narrator track without DRC is not preferred to a normal one with it, and no rule needs an exception.

With the option off, there is no special rule: a narrator track without DRC goes before a normal one with DRC.

### Names and archive

The label of the track does not change, so a file of a direct format is named `[id].en-desc.m4a`, and the user can see what it is. With the option on, the ignored tracks do not count to decide if a name needs an ending.

The archive does not record the option, as it does not record other variants. Recording it would change its format for a case without known videos.

A narrator track recognized only by its name has the same label as the normal one. With the option off, the normal track can then have an ending that it does not have with the option on. An existing file is never overwritten.

## Notes for the implementation

- Remove the ignored tracks once, from the formats that `resolve_tracks`, `resolve_audio_files`, `select_audio`, `same_audio_with_any_quality` and `missing_audio_reason` receive, and not in each rule. The explanations need to know which ones were removed.
- With the option off, compare the language without the `-desc` part, so that `es-ES-desc` satisfies Spanish (Spain). A label that is only `desc` has no language.
- `engine.py` also calls `select_audio` for the data of the original audio of the report.
- The control is a switch, as the one of `update-application-from-github`. The minimum height of the window has to grow so that every option is visible.

## Relation with the other Changes

This Change only adds requirements with new names, so it can be archived in any order. "Narrator tracks" mentions the rule that `avoid-compressed-dynamic-range` adds to `audio-selection`. `update-application-from-github` adds another setting to the same window, in another requirement.
