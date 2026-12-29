## Verified

- In the code of #89: videos use the track with the highest bitrate, and "Audio only" puts AAC before the bitrate. Both use the same function, so the rule can be a parameter.
- In the code of #89: the work folder depends on the selected tracks, so the partial files of two qualities are never mixed.
- In yt-dlp 2026.12.12: the bitrate of a YouTube track is the average one when YouTube gives it. By default, yt-dlp compares first the quality level that YouTube declares, then the codec, with Opus before AAC, and then the bitrate.

Not verified, because no request was made to YouTube: how often the highest bitrate is Opus. The appearance on Windows was not checked either.

## Decisions

### What "Best quality" means

This is a proposal: the owner accepts or changes it when approving this Change. The highest bitrate is the rule that videos already use, so the same words mean the same in both places. Its limit is that bitrates of different codecs are not equivalent: an Opus track can sound better than an AAC one with a slightly higher bitrate. The two are close in that case, and the log and the report say the codec and the bitrate that were saved.

Option B needs the quality level that YouTube declares, as yt-dlp does, to avoid choosing a low Opus. It is possible, but it adds a rule that the user cannot see.

### Two separate qualities for the audio

The purposes are different: an audio file has to open in a phone or a car, while a video usually plays on the computer. That is why the defaults are different, and why one setting does not change the other. The advanced window says that its setting does not affect "Audio only".

"Most compatible (M4A)" names the file that the user gets, and "Most compatible (AAC)" the track, because a video is not an M4A file. In both cases, a language without AAC is saved with what it has.

### Archive

An entry records what the user requested: language and quality. Without the quality, an archived M4A would block "Best quality".

If both qualities give the same track now, downloading it again would give the same file, so the new quality is only recorded. It needs one inspection of the video, and only the first time.

The entries without quality are the ones of the version before this Change, which always preferred AAC.

An archived video is not downloaded again when the advanced setting changes. It is the rule for the resolution, the container and the languages of a video, and this Change does not alter it.

### Names

They do not change: `.m4a` and `.opus` already distinguish the files of one language.

## Out of this Change

YouTube also offers some tracks with a compressed dynamic range, and yt-dlp marks them as "DRC". The application does not distinguish them, so one with a higher bitrate could be selected. It already happens today, and it is not verified with a real video.

## Relation with the other Changes

`unify-download-archives` does not change the archive of audio. The two do not modify the same requirements, so they can be archived in any order.
