# Uninstallation

## Portable application

1. Cancel active work and close YouTube Smart Downloader. Wait for any tool installation or update to finish.
2. Delete `YouTubeSmartDownloader.exe` and any extracted release documents or shortcuts you created. If an update was interrupted, delete also `YouTubeSmartDownloader.ytsd-previous.exe` and the files `YouTubeSmartDownloader.ytsd-update-*.exe` next to it; with a renamed executable, they start with its name. On Linux, these names do not end in `.exe`. There is no application installer, Windows service, scheduled task or autorun entry to remove. On Linux, delete the extracted folder `YouTubeSmartDownloader`, and on macOS also `YouTubeSmartDownloader.app` if you moved it.
3. To remove preferences, the release cache and the record of the last tool update errors, open `%APPDATA%` in File Explorer and delete only the `YouTubeSmartDownloader` folder. Keep it if you want to preserve preferences for a later version.
4. The tools that the application downloaded (yt-dlp, FFmpeg/ffprobe and Deno) and the record of which copies you chose are in `%LOCALAPPDATA%\YouTubeSmartDownloader`. Open `%LOCALAPPDATA%` in File Explorer and delete only that folder. Other installations of those tools are not affected. If you keep using the application, it returns to the first copy of each tool in PATH, or offers to download it.
5. Downloaded videos, audio and subtitles are not deleted automatically. In your chosen download destination, you may separately remove `.ytsd-work`, `download-reports`, `.ytsd-video.txt`, `.ytsd-audio.txt` and `.ytsd-subtitles.txt`, and the `.ytsd-archive.txt`, `.ytsd-clips.txt`, `.ytsd-reports` and `download-report.json` of version 0.4.1 or earlier, if you no longer need them. Partial downloads cannot resume after deleting their work files. Removing the archive of the videos, the audio or the subtitles allows those downloads again; for the videos, remove also the two old files if they exist. Except `download-reports` and `.ytsd-reports`, these files may also be inside automatically created source subfolders. Preserve any media or reports you want to keep.

On Linux, the folders of steps 3 and 4 are `~/.config/YouTubeSmartDownloader`, `~/.cache/YouTubeSmartDownloader` and `~/.local/share/YouTubeSmartDownloader`, or the ones inside `$XDG_CONFIG_HOME`, `$XDG_CACHE_HOME` and `$XDG_DATA_HOME` if you define those variables. On macOS, they are `~/Library/Application Support/YouTubeSmartDownloader` and `~/Library/Caches/YouTubeSmartDownloader`; an earlier version can also have left preferences in `~/.config/YouTubeSmartDownloader`.

## Recover the previous version after an interrupted update

During an update, the previous version stays next to the new one as `YouTubeSmartDownloader.ytsd-previous.exe` until the new one opens. If the computer turned off at that moment and the application is missing or does not open:

1. Open the folder of the application.
2. If `YouTubeSmartDownloader.exe` is there but does not open, delete it.
3. Rename `YouTubeSmartDownloader.ytsd-previous.exe` to `YouTubeSmartDownloader.exe`.

On Linux, both names are the same without `.exe`. On macOS, the application does not replace itself. If you had renamed the executable, both files start with your name. You can also download any version again from [GitHub Releases](https://github.com/ipeidro-source/youtube-smart-downloader/releases).

## External tools

yt-dlp, FFmpeg/ffprobe and Deno are separate programs and may be shared with other applications. The copies downloaded by this application are only its own and are removed in step 4. Other copies are not removed with the downloader. Uninstall them only if you no longer need them elsewhere.

Versions up to 0.3.1 installed them with winget. If that is your case, inspect the exact packages first:

```powershell
winget list --id yt-dlp.yt-dlp --exact
winget list --id yt-dlp.FFmpeg --exact
winget list --id DenoLand.Deno --exact
```

To remove a package that you have decided is no longer needed, run its corresponding command:

```powershell
winget uninstall --id yt-dlp.yt-dlp --exact
winget uninstall --id yt-dlp.FFmpeg --exact
winget uninstall --id DenoLand.Deno --exact
```

FFmpeg and ffprobe belong to the same package. If a tool was installed manually or through another package manager, use that installation method's uninstaller instead. Restart open terminals and applications after changes to PATH. Do not remove unrelated packages or whole PATH entries without checking their ownership.
