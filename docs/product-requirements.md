# Product scope and requirements

Requirements are normative; they do not prove that something is implemented or accepted. See the [current status](status.md) for limitations, the [usage guide](usage.md) for instructions and `openspec/specs/` for the detailed behaviour.

## Problem and users

YouTube offers many videos with several dubbed audio tracks, regional variants of a language and published or automatic subtitles. Ordinary downloaders take the default audio, and choosing tracks with yt-dlp needs commands and knowledge of its formats. People who want to keep videos that they are authorized to download need to choose languages by name, repeat that choice for a whole list, and know what they really got.

The core is **choose the source, languages and quality; download exactly those tracks; validate the file; report what was missing**. Everything runs on the user's computer, without accounts or telemetry.

## Scope

- Individual videos, playlists, and lists of videos written by the user in a TXT file.
- Several audio languages and subtitles per video, with regional variants, order and playback default.
- Published subtitles and, if the user allows them, the automatic ones.
- A maximum video quality, and MKV or MP4 output.
- Only the subtitles or only the audio, as separate files, when the user does not need the video.
- A fragment of a video, with start and end, for an individual video or for each line of a TXT file.
- Browser impersonation, to reduce the requests that YouTube rejects because they do not come from a browser.
- Download, verification and update of the external tools that do the work.
- Update of the application itself from its GitHub releases, after confirmation. On macOS, it only announces the new version.

Outside the product: general-purpose editing, arbitrary transcoding, such as converting audio to MP3, and changes to files already downloaded, which belong to tools such as MediaTrack Forge; sites other than YouTube; signing in to YouTube or importing browser cookies; a proxy, a VPN or any promise of anonymity; and circumventing access controls.

Active live streams, channels and searches as a source, several downloads at once, and systems or processors other than the ones of the published packages, are not supported. Each one needs separate owner approval; the ones already requested are in the [Issues](https://github.com/ipeidro-source/youtube-smart-downloader/issues).

## Functional requirements

### Source

- **FR-01:** Accept links to individual videos in their usual forms, including Shorts and shortened links, and links to playlists. Reject the rest with an explanation.
- **FR-02:** When a link contains a video and a playlist, ask which one to download.
- **FR-03:** Import a UTF-8 TXT file with one video per line. Show invalid and duplicate lines before accepting it, and keep the order of the file.
- **FR-04:** Accept an optional start and end for an individual video and for each TXT line. A blank start means the beginning and a blank end the end of the video. Playlists are always whole videos.

### Languages and quality

- **FR-05:** Request one or more audio languages and choose their order and the playback default.
- **FR-06:** Distinguish regional variants, such as Spanish from Spain and from Latin America. Never replace a requested variant with another one silently. Offer an "any region" option.
- **FR-07:** Let the user decide what happens when none of the requested audio languages exists: skip the video or use the original audio. Report every missing language.
- **FR-27:** Ignore the audio tracks with a narrator that describes what happens on screen, unless the user turns off this option. If a requested language only has tracks of that kind, count it as missing and say why.
- **FR-08:** Request zero or more subtitle languages. Prefer published subtitles and use automatic ones only with permission. If one cannot be downloaded, produce the video without it and say so.
- **FR-09:** Select the best video within the chosen limit: best available, 1080p, 720p or 480p. Never exceed it. Use the audio track with the highest bitrate of each language, or the most compatible one if the user prefers it. Use a track with a compressed dynamic range only if there is no other one.

### Output

- **FR-10:** When the video is downloaded, produce one MKV or MP4 file per video or fragment, with the video, the selected audio tracks and the embedded subtitles. Copy the streams when the container admits them and convert only what is necessary.
- **FR-11:** In a video, label every track with its language, including the region, and mark one default audio. In an audio or subtitle file, the name includes the language with its region. Two different audio tracks never compete for the same name.
- **FR-12:** Validate the file before publishing it. Never overwrite a file of the user.
- **FR-13:** Save to the chosen folder, optionally in a subfolder named after the source, with names that are valid on the three systems and numbered entries for lists.
- **FR-14:** Remember what was already downloaded to each folder, so that repeating a list only downloads what is missing. Keep one record for each kind of content (video, audio and subtitles), with whole videos and fragments, and respect the records of earlier versions.
- **FR-24:** Let the user download only the subtitles, as one SRT file for each language, without requesting video or audio. A video already downloaded does not prevent it. A subtitle already recorded is not downloaded again to the same folder, also if its file was deleted.
- **FR-25:** Let the user download only the audio, as one file for each different track of the selected languages, without requesting video and without converting it, in the most compatible format or with the best quality. Neither the audio nor the video prevents downloading the other one later.

### Execution

- **FR-15:** Process lists in order. The failure of one video does not stop the others, except when YouTube keeps rejecting every request: then stop, explain it and report the videos not processed.
- **FR-16:** Show progress, allow cancellation, and reuse compatible partial work when the user tries again.
- **FR-17:** Write a report of each session with the result of every video, the tracks included and the ones missing. Keep every report in a visible folder, without overwriting the earlier ones.
- **FR-18:** Offer automatic browser impersonation or a specific browser family among the ones that the installed yt-dlp supports. Never change a specific choice silently.

- **FR-23:** When YouTube limits the requests, wait and try again once. Leave a pause between the videos of a list. Let the user configure both waits.

### Tools and preferences

- **FR-19:** Check yt-dlp, FFmpeg, ffprobe and Deno before enabling downloads. Offer to download the missing ones.
- **FR-20:** Install and update tools only after confirmation, verify their integrity and allow going back to the previous copy. Never modify the copies installed by the user.
- **FR-21:** Remember languages, the quality of the video and of the audio, container, folder and the other preferences between sessions, but not links, fragments or the choice of downloading only the subtitles or the audio.
- **FR-22:** Explain in plain language the failures that the user can solve, such as an outdated yt-dlp.
- **FR-26:** Announce new versions of the application and, after confirmation, download, verify and install them. If it fails, the version in use continues to work. Let the user turn off the check at startup.

## Acceptance scenarios

| ID | Input | Action | Expected result |
| --- | --- | --- | --- |
| AC-01 | Video with Spanish (Spain) and English audio | Request both, English as default | One file with both tracks in the requested order; English plays by default |
| AC-02 | Video with only generic Spanish audio | Request Spanish (Spain), policy "Skip video" | Skipped and reported; the generic track is not presented as Spain |
| AC-03 | The same video | Request Spanish (any region) | Downloaded with the generic track |
| AC-04 | Video without the requested languages | Policy "Use original/default" | Downloaded with the original audio, reported as fallback |
| AC-05 | Video with only automatic subtitles | Automatic subtitles disabled, then enabled | Reported as missing, then embedded |
| AC-06 | Video available in 2160p | Limit 720p | Video of 720p or less |
| AC-07 | Playlist with an unavailable video | Download | The other videos are downloaded in order; the failure is reported |
| AC-08 | Link with video and playlist | Download | The user chooses before anything starts |
| AC-09 | TXT with invalid and duplicate lines | Import | The problems are shown and only the valid lines are imported if accepted |
| AC-10 | TXT with two ranges of one video | Download | Two different fragments |
| AC-11 | Video of 10 minutes | Start 01:30, end 03:00 | Fragment of about 90 seconds, with subtitles in time |
| AC-12 | Video of 1 minute | Start 02:00 | Fails before downloading media |
| AC-13 | List already downloaded to the folder | Download again | Nothing is downloaded again; reported as archived |
| AC-14 | Final name already in use by another file | Download | The existing file does not change and the video is reported as failed |
| AC-15 | Download in progress | Cancel and repeat | Finished videos are kept and compatible partial work is reused |
| AC-16 | Codecs that MP4 output does not copy | Choose MP4 | Valid MP4, converting only those streams |
| AC-17 | Saved browser family that is no longer available | Download | Fails with an explanation, without changing the profile |
| AC-18 | Computer without the tools | Start the application | Downloads blocked and one confirmed step to get the tools |
| AC-19 | Video whose subtitle YouTube keeps limiting | Download | One wait and one retry, and then the video without that subtitle and a visible warning |
| AC-20 | List in which YouTube asks for a bot check | Download | One wait and one retry; if it continues, the list stops and the rest is reported as not processed |
| AC-21 | Advanced settings | Change a wait and restart | The new value is kept and used; a value out of range cannot be saved |
| AC-22 | Video already downloaded to the folder, with subtitles in two languages | Download only the subtitles | Two SRT files; no video or audio is requested and the archive of videos does not change |
| AC-23 | Video in which one of two subtitles fails | Download only the subtitles, and repeat it later | The other one is saved and the failure reported; the repetition only requests the missing subtitle |
| AC-24 | Video with two audio languages | Download only the audio, and then the video | Two audio files that were not converted, and then the video, in the same folder |
| AC-25 | Any choice of what to download | Restart the application | The video is selected, and the other preferences are kept |
| AC-26 | Three downloads to one folder: video, audio and subtitles | Look at the folder | Three reports, one record for each kind of content, and nothing overwritten |
| AC-27 | SRT file already downloaded and then deleted | Download only the subtitles again | Reported as already archived; nothing is requested for that language |
| AC-28 | Folder with the records of version 0.4.1 | Repeat a recorded video, and then download another one | The first one is reported as archived; afterwards one file has every record |
| AC-29 | Video with AAC and a better Opus track, already downloaded as M4A | Download only the audio with "Best quality" | The Opus track is saved without converting it, and the M4A file does not change |
| AC-30 | Video whose original track and best Spanish track are different, with the same language and format | Download only the audio, with "Original / default" and "Spanish (any region)" | Two files, one of them with the ending `original`, in any order of the languages |
| AC-31 | Newer version published | Start the application on Windows or Linux and choose "Update now" | It opens in the new version, with the same name, folder and preferences |
| AC-32 | New version that does not start | Choose "Update now" | The previous version continues to work under its original name, with an explanation |
| AC-33 | Newer version published | Choose "Later" | Nothing is downloaded or changed |
| AC-34 | Video with a normal English track and a narrator one with a higher bitrate | Request English with the default settings, and then with "Ignore narrator tracks" off and another folder | The normal track, and then the narrator one |
| AC-35 | Video whose only Spanish audio has a narrator | Request Spanish (any region) with the default settings, policy "Skip video" | Skipped; the reason says that Spanish is only available with a narrator and which option to turn off |

Automated tests cover the logic with synthetic data and local media, not with real YouTube requests. That does not replace the owner's manual acceptance on Windows and Linux. The macOS preview has no manual acceptance.

## Non-functional requirements

- No accounts, telemetry or remote storage. The network connections are the ones in the [privacy policy](PRIVACY.md).
- Windows x64 and Linux x64 (Ubuntu 24.04), and macOS with Apple Silicon as a preview. Portable, without administrator privileges or changes to PATH.
- A responsive interface during downloads and tool operations. Closing it stops the processes that it started.
- Language evidence comes from the metadata of YouTube, never from speech recognition, and the interface does not claim more.
- Personal yt-dlp configuration does not affect the result.
- Tests never need copyrighted or personal media, secrets or YouTube requests.
