# Usage

How to install and use the application on Windows, Linux and macOS. It has the same functions on the three systems, except the [update of the application](#update-the-application) on macOS. What it cannot do is in the [current limitations](status.md#operational-limitations), and how to remove it in [uninstallation](UNINSTALL.md).

## Install

Download the file for your system from the [latest release](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest). There is no installer, and the application needs neither Python nor administrator permission. The packages for Linux and macOS exist since version 0.6.0.

`SHA256SUMS.txt`, in the same release, has the checksum of each file. It shows that the download is complete, but not who published it.

### Windows

For Windows x64. Extract `YouTubeSmartDownloader-X.Y.Z-Windows-x64.zip`, or download only `YouTubeSmartDownloader.exe`, and open the executable. Keep it in a folder in which you can write, so that it can update itself. It is not signed, so SmartScreen can ask you to confirm its origin.

### Linux

For Linux x64. It is checked on Ubuntu 24.04; other distributions can work, but are not checked. In the folder of the download:

```bash
tar -xzf YouTubeSmartDownloader-*-Linux-x64.tar.gz
./YouTubeSmartDownloader/YouTubeSmartDownloader
```

The executable already has permission to run. Keep the folder where you can write, so that the application can update itself. <!-- #127 --> It does not add an entry to the menu of applications, and some desktops show a generic icon in their bar.

### WSL

On Windows, use the Windows application. The Linux one also opens on WSL 2, with [Windows 11 or Windows 10 build 19044 or later](https://learn.microsoft.com/windows/wsl/tutorials/gui-apps), and is installed as on [Linux](#linux), inside the distribution. Things to know:

- It is a separate installation: it shares neither preferences nor tools with the Windows one.
- The default destination is inside the distribution. To open it from Windows, use `\\wsl.localhost\<distribution>` in File Explorer. To save in a Windows disk, choose a folder inside `/mnt/c`.
- If it cannot open the browser, it shows the address so that you can copy it.

### macOS

Only for Apple Silicon (arm64), and **only a preview**: it is tested automatically, but nobody has tested it by hand. The FFmpeg that it downloads declares macOS 26 as its minimum, so earlier versions are not supported.

Extract `YouTubeSmartDownloader-X.Y.Z-macOS-arm64-preview.zip` and open `YouTubeSmartDownloader.app`. It has no Apple signature, so macOS blocks it. If you trust its origin, try to open it once, and then use **System Settings > Privacy & Security > Open Anyway**, as [Apple explains](https://support.apple.com/102445). Some versions may not allow it: in [tests by others with macOS 26.6](https://eclecticlight.co/2026/08/11/how-can-you-run-code-that-hasnt-been-notarised/), an application of this kind did not open without changing the security settings of the system. We do not recommend changing them for this application.

### Folders of the application

The application keeps its own data in folders called `YouTubeSmartDownloader`, inside these ones:

| Content | Windows | Linux | macOS |
| --- | --- | --- | --- |
| Preferences | `%APPDATA%` | `~/.config` | `~/Library/Application Support` |
| Releases found on GitHub | `%APPDATA%` | `~/.cache` | `~/Library/Caches` |
| Downloaded tools | `%LOCALAPPDATA%` | `~/.local/share` | `~/Library/Application Support` |

On Linux, the variables `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and `XDG_DATA_HOME` replace them if they are defined. The first destination of the downloads is the `Downloads` folder of the user or, on Linux, the downloads folder of the desktop, such as `~/Descargas`.

## Choose the source

| Source | How | Notes |
| --- | --- | --- |
| Video | Paste its link | `watch`, `shorts`, `live`, `embed` and `youtu.be` links, also from `music.youtube.com` |
| Playlist | Paste its link | Always complete videos |
| Your own list | **Import links...** | TXT file, described below |

The link must start with `https://` or `http://`. If it contains a video and a playlist, the application asks which one you want when you click **Download**. Channels, searches and other sites are not accepted. The time in a link (`t=90`) is ignored; use **Start** and **End**.

### TXT lists

A UTF-8 text file with one video per line and, optionally, its start and end separated by semicolons:

```text
# Lines that start with #, ; or ] are comments
https://www.youtube.com/watch?v=abcdefghijk
https://www.youtube.com/watch?v=abcdefghijk;01:30;03:00
https://www.youtube.com/watch?v=abcdefghijk;;00:45
https://www.youtube.com/watch?v=abcdefghijk;01:30;
```

The lines download the whole video, from 01:30 to 03:00, the first 45 seconds, and from 01:30 to the end. A line with a range needs both semicolons, even if a time is blank.

Playlists and links with a video and a playlist are not valid in a TXT file. Invalid and repeated lines are shown before importing, and you decide whether to continue with the rest. The same video can appear several times with different ranges.

## Choose what to download

**What to download** applies to every kind of source and to the next download. The application always starts with **Video**.

| Choice | Result |
| --- | --- |
| Video | One file per video, with its audio and subtitles |
| Audio only | One audio file for each language, without requesting video or subtitles |
| Subtitles only | One SRT file for each subtitle language, without requesting video or audio |

The controls that have no effect on the choice are disabled and keep their values. See [Only the audio](#only-the-audio) and [Only the subtitles](#only-the-subtitles).

## Download a fragment

Write **Start**, **End** or both, for an individual video. Accepted formats are seconds (`90`), `MM:SS` (`01:30`) and `HH:MM:SS` (`01:02:30`), without decimals. For more than 59 minutes use hours or only seconds: `90:00` is not valid, `01:30:00` and `5400` are.

The cut is fast and approximate: it can differ by a couple of seconds. The range must be inside the video. Changing the link clears both fields.

A failed fragment is downloaded again from the beginning, while a whole video continues where it stopped. In rare cases, a fragment can have a gap without any warning: see the [current limitations](status.md#operational-limitations).

## Choose languages

Add languages with the search box, by name or code. **Up** and **Down** change the order of the tracks in the file, and **Set default** marks with `*` the audio that plays by default.

| You request | It accepts |
| --- | --- |
| Spanish (Spain) | Only tracks labelled `es-ES` |
| Spanish (Latin America) | Only `es-419`. Tracks labelled with a country, such as `es-MX` or `es-US`, are accepted by "any region" |
| Spanish (any region) | Any Spanish track, generic or regional |
| English (any region), Portuguese, Chinese... | Any variant of that language |
| English (United States), Portuguese (Brazil)... | Only that variant |
| Original / default | The track that YouTube marks as original. Without a mark, its default one, reported as unverified |
| Automatic | The one that yt-dlp prefers, reported as unverified |

If several tracks fit, the [quality of the audio](#choose-quality-and-format) decides. A track with a compressed dynamic range (DRC), which makes quiet and loud sounds more alike, is only used if no other one fits. A track with a narrator who tells what happens on screen (audio description) is ignored, unless you turn off **Ignore narrator tracks** in the [advanced settings](#advanced-settings). If some languages are missing, the video is downloaded with the rest and the log says which ones are missing. If **none** of the audio languages exists, **If no requested audio**, in the [advanced settings](#advanced-settings), decides: **Skip video** or **Use original/default**.

The languages come from the labels of YouTube. The application does not listen to the audio, so it cannot detect a wrong label.

### Only the audio

Select **Audio only** in **What to download**. Each available language is saved as `Title [id].es-419.m4a`: the same name as the video, plus the label of the track. It works with the same sources and also with fragments.

- **Quality:** the audio is copied as YouTube delivers it, and never converted to MP3 or another format. The log and the report say the codec and the bitrate.
  - **Most compatible (M4A)**, by default: `.m4a` if the language exists in AAC, which more devices play, and `.opus` if it only exists in Opus.
  - **Best quality:** the track with the highest bitrate, as `.opus` or `.m4a`. In some videos it is the same M4A.
- **Two tracks with the same language:** if "Original / default" or "Automatic" gives another track than the language, both are saved. The one with the highest bitrate, without DRC if possible, keeps the normal name, and the other one ends in `.original` or `.automatic`: `Title [id].es.m4a` and `Title [id].es.original.m4a`. The name depends on the tracks of the video, so a single file can also have that ending. It has none if the name is already different, as in `.es.m4a` and `.es.opus`.
- **If a language is missing or fails**, the others are saved. The log and the report say which one and why. If none of them exists, **If no requested audio** decides, as in a video.
- **A file that already exists** is not changed or requested again.
- **The record of the downloaded audio** is separate from the one of the videos: you can download the audio of a video that you already have, and the reverse. It works by language and quality, so adding a language only downloads that one, and with the other quality only the tracks that are different are downloaded, next to the files that you have. A file that you moved or deleted is not downloaded again. See [Download something again](#download-something-again).

### Subtitles

They are optional and, when you download the video, are embedded in its file. To get them as separate files, see [Only the subtitles](#only-the-subtitles). Published subtitles are always preferred. **Allow automatic subtitles** also accepts the ones that YouTube generates or translates automatically, whose quality varies. Subtitles do not have to match the audio languages.

If YouTube does not deliver a subtitle, the video is saved without it, the log and the report say which one is missing, and the summary shows how many videos are affected. To try it again, repeat the same source later with the same folder and **Subtitles only**. With another source, such as one video of a list, the subfolder and the number in the name can be different.

### Only the subtitles

Select **Subtitles only** in **What to download** and at least one subtitle language. Each available language is saved as `Title [id].es-419.srt`: the same name as the video, plus the label of the subtitle. In a fragment, the text is clipped and starts at zero.

- **A file that already exists** is not changed or requested again.
- **If a language fails**, the others are saved. The log and the report say which one failed and why. Repeat the download to request only what is missing.
- **The record of the downloaded subtitles** is separate from the ones of the videos and the audio: you can get the subtitles of a video that you already have, and download the video later. It works by language, so adding one only downloads that one, and a file that you moved or deleted is not downloaded again. Automatic subtitles are recorded too. To replace a file, see [Download something again](#download-something-again).
- **Repeating a list** does not ask YouTube for the videos whose selected languages are all recorded. A file that was in the folder without a record, for example from an earlier version, is respected but not recorded, so its video is inspected every time.

To add the files to a video, use a tool such as [MediaTrack Forge](https://github.com/ipeidro-source/media-track-forge).

## Choose quality and format

**Quality** depends on what you download, and the application remembers one value for the video and another one for only the audio:

| What to download | Quality |
| --- | --- |
| Video | The best available up to the limit: 1080p, 720p or 480p. If the video has nothing within it, it is skipped |
| Audio only | **Most compatible (M4A)** or **Best quality**. See [Only the audio](#only-the-audio) |
| Subtitles only | It does not apply |

The quality of the audio inside the videos is **Audio in videos**, in the [advanced settings](#advanced-settings).

**Format** is MKV (recommended) or MP4. Both admit several audio tracks and subtitles. MP4 may need to convert some streams, which takes longer. Some players only show one audio track or no subtitles in MP4.

## Advanced settings

**Advanced settings...** opens a window with the options that most downloads do not need to change. **Save** applies them to the next download and remembers them.

| Setting | Default | Meaning |
| --- | --- | --- |
| If no requested audio | Skip video | What to do when a video has none of your audio languages |
| Audio in videos | Best quality | **Best quality** uses the track with the highest bitrate of each language. **Most compatible (AAC)** prefers AAC, which more devices play; a language without AAC uses what it has. It does not affect **Audio only** |
| Ignore narrator tracks | On | See [Narrator tracks](#narrator-tracks) |
| Impersonation | Automatic | See below |
| Wait before trying again | 60 seconds | From 10 to 3600. Used when YouTube limits the requests or asks for a bot check |
| Pause between videos | 10 seconds | From 0 to 600. Used in playlists and imported lists; 0 disables it |
| Look for new versions at startup | On | See [Update the application](#update-the-application) |

### Narrator tracks

Some videos have a track with audio description, in which a narrator tells what happens on screen. **Ignore narrator tracks** applies to the videos and to **Audio only**:

- **On:** those tracks are treated as if the video did not have them. If the only track of a language has a narrator, that language is missing; the log or the reason of the skipped video says so.
- **Off:** they are like any other track of their language, so one of them is downloaded if it has a higher bitrate with **Best quality**. "Original / default" and "Automatic" still prefer the normal track.

What you already downloaded is not downloaded again after changing this setting. To get the other track, use another folder. The application recognizes these tracks by the labels of YouTube, not by listening to them.

### Limits of YouTube

YouTube limits how much can be requested in a short time, and does not publish how much. When it rejects a request, the application waits and tries again once:

- **A subtitle:** if it is rejected again, the video is saved without it. With **Subtitles only**, the list stops if YouTube does not deliver any subtitle of a video.
- **A video, or its audio:** if it is rejected again, the list stops, because the others would fail too. Repeat the same list later, with the same folder and options: the videos already downloaded are skipped without asking YouTube again.

If it happens often, use longer waits. A block can last an hour or more.

### Impersonation

YouTube can reject or limit requests that do not look like the ones of a browser. With this option, yt-dlp imitates the network characteristics of one:

- **Automatic** (recommended): yt-dlp decides.
- **A browser family**, such as Chrome or Firefox: it is used in all the requests of the download. Only the ones that the installed yt-dlp supports appear.

It does not hide your IP address, it is not a VPN and it does not make you anonymous. It does not use your browser, its cookies or your YouTube account either.

## Download and results

**Download** saves the preferences and starts. **Cancel** stops the work and keeps what is already finished; repeating the same download with the same folder and options continues where possible. One download runs at a time, and the videos of a list one after another. If one fails, the next ones continue, except when [YouTube is rejecting every request](#limits-of-youtube).

At the end, a summary counts the downloaded, already archived, skipped and failed videos, and the ones with missing subtitles or not processed. With **Audio only** and **Subtitles only**, it also counts the videos whose files were already in the folder without a record. In the destination folder:

| File | Content |
| --- | --- |
| `Title [id].mkv` | The result. Lists add the position (`001 - `) and fragments the range |
| `Title [id].es.m4a`, `Title [id].es.opus` | The audio of a language, only with **Audio only** |
| `Title [id].es.original.m4a`, `Title [id].es.automatic.m4a` | Another audio track with the same language, if the video offers a better one. See [Only the audio](#only-the-audio) |
| `Title [id].es.srt` | A subtitle, only with **Subtitles only** |
| `download-reports/` | One report for each session, with the date and time of its start in the name: tracks included, missing languages and errors |
| `.ytsd-video.txt` | Videos and fragments already downloaded to this folder |
| `.ytsd-audio.txt` | Audio already downloaded to this folder with **Audio only**, by language and quality |
| `.ytsd-subtitles.txt` | Subtitles already downloaded to this folder with **Subtitles only**, by language |
| `.ytsd-work/` | Partial work, deleted when each video finishes |

With **Create a subfolder for the source**, the results go to a folder with the name of the video, playlist or TXT file. The reports stay in `download-reports`, in the destination folder that you chose.

Version 0.4.1 and earlier ones saved the reports in `.ytsd-reports/`, with a copy of the last one in `download-report.json`. The application does not use, change or delete those files any more; you can delete them if you do not need them.

Version 0.4.1 and earlier ones recorded the videos in `.ytsd-archive.txt` and the fragments in `.ytsd-clips.txt`. Those records are still valid. The next time that a video or fragment is downloaded to the folder, they are joined in `.ytsd-video.txt` and the old files are deleted. If you go back to one of those versions, it does not read the new file.

### Download something again

What is recorded in an archive is not downloaded again to the same folder, even if you deleted the file. For a video, changing the languages, the quality or the format makes no difference either. For another version, use a different folder. To repeat it in the same one, move or delete its file and remove its line from the archive:

| Archive | Lines |
| --- | --- |
| `.ytsd-video.txt` | One for each whole video (`youtube abcdefghijk`) and one for each fragment, with its start and end in seconds (`youtube abcdefghijk 90-180`). Without an end, it is `inf` (`youtube abcdefghijk 90-inf`) |
| `.ytsd-audio.txt`, `.ytsd-subtitles.txt` | The same, plus the language that you requested (`youtube abcdefghijk es`), with one line for each language. The audio downloaded with **Best quality** has `best` at the end (`youtube abcdefghijk es best`) |

If the folder still has `.ytsd-archive.txt` or `.ytsd-clips.txt`, remove the line from them too, because they are also read.

## Tools

yt-dlp, FFmpeg/ffprobe and Deno do the real work. If one is missing, the application offers to download it from GitHub, on Windows, Linux x64 and macOS with Apple Silicon. On other computers, such as Linux on ARM, install them yourself so that they are in PATH. The application does not use package managers such as winget, APT or Homebrew. On macOS, an application opened from Finder does not see the tools installed with Homebrew, so it offers its own download.

The **Tools** window has:

- **Try latest:** the newest version of a tool, without the usual wait of three days.
- **Go back:** the copy used before the last change.
- **Let this app manage them...:** replaces the copies that you installed with its own, which it can update.
- **Show advanced:** versions, origins and paths, and the nightly channel of yt-dlp.

## Update the application

At startup, the application asks GitHub whether there is a newer version. If so, a notice shows both versions and the size. **What is new** opens its page.

- **Update now** downloads the new version, checks it, starts it once to test it and puts it in the place of the current one, with the same name and folder. The application closes and opens again in the new version, with your preferences. You can cancel until the replacement begins.
- **Open download page**, on macOS, takes the place of **Update now**: the application does not replace itself there. Download the new version, close the application and replace `YouTubeSmartDownloader.app`. <!-- #127 -->
- **Later** changes nothing. The notice appears again at the next start.

To check at any time, use **About > Check for updates**. To stop the check at startup, turn off **Look for new versions at startup** in the [advanced settings](#advanced-settings).

If something fails, the version that you have continues to work. If the new version does not open, the previous one is restored. Things to know:

- **Other windows:** close the other windows of the application before updating, also the ones of copies in other folders. The application does not detect the ones that another user of the computer has open from a shared folder; close them too.
- **Protected folder:** if the application cannot write in its own folder, it explains it and offers to open the page of the version. It never asks for administrator permission.
- **The system** can block the new version: on Windows, also the antivirus, because it is not signed. In that case nothing is replaced. <!-- #127 -->
- **A link to the executable**, on Linux, is still valid: the real file is replaced. <!-- #127 -->
- **Extracted documents:** the ones that came in the package are not updated. **About > Licenses** has the license and the notices of the version in use, and the package of each release has all its documents.
- **Interrupted update:** if the computer turned off during the replacement, the previous version may be next to the executable, as `YouTubeSmartDownloader.ytsd-previous.exe`, without `.exe` on Linux. <!-- #127 --> See [how to recover it](UNINSTALL.md#recover-the-previous-version-after-an-interrupted-update).

Version 0.4.2 and earlier ones for Windows do not have this function: download the new version yourself once.

## Common problems

| Problem | What to do |
| --- | --- |
| The application does not open on Linux | Open it from a terminal to see the reason. "Cannot load default config file" means that the system has no configuration of fonts: on Ubuntu, `sudo apt install fontconfig` |
| macOS blocks the application | See [macOS](#macos) |
| "This app cannot download ... for this computer" | There are no downloads for its processor. Install those tools yourself, so that they are in PATH, and restart the application |
| Downloads stop working, or the message mentions the player challenge | yt-dlp is usually outdated: use **Update tools** and, if nothing is offered, **Tools > Try latest** |
| The video is skipped because of the audio | The message lists the available languages. Check the requested variant, try "any region" or change **If no requested audio** in **Advanced settings** |
| "FFmpeg could not process the media" | The message includes the reason. With "unknown timestamp", YouTube offered that quality only in a format that cannot always be merged: choose a lower quality |
| "A part of the media could not be downloaded" | The result would have a gap, so it is not saved. Repeat the download with the same folder and options. If it keeps failing, choose a lower quality |
| "The final file appears incomplete", or another error about the final file | The result is not valid, so it is not saved. Repeat the download: its video and audio are requested again. If it always fails, each attempt downloads everything again |
| "Could not delete the incomplete media of the previous attempt" | Close the programs that use files of the download folder and repeat the download, which starts again from the beginning |
| "Not available in a supported format" | With **Audio only**, YouTube offers that language neither in AAC nor in Opus. Download the video instead |
| "This video has no ... subtitles" | The message lists the published languages. Check the requested variant, or allow automatic subtitles if the message mentions them |
| "already exists" | Move or rename that file; the finished work is reused on the next attempt |
| "Already archived" | See [Download something again](#download-something-again) |
| "Impersonation profile unavailable" | Choose **Automatic** in **Advanced settings > Impersonation**, or update yt-dlp |
| "YouTube is rejecting requests" | Wait, from some minutes to some hours, and repeat the download. See [Limits of YouTube](#limits-of-youtube) |
| "Another window ... is open" when updating | Close every other window of the application and try again |
| "The new version does not start" | The system may be blocking it; on Windows, also the antivirus. Your version has not changed. Download the new one from its page and check the message of the system <!-- #127 --> |
| The video needs to sign in, such as a private one | Not supported |
