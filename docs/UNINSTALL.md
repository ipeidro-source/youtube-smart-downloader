# Uninstallation

## Portable application

1. Cancel active work and close YouTube Smart Downloader. Wait for any tool installation or update to finish.
2. Delete the application and any shortcuts that you created:

   | System | What to delete |
   | --- | --- |
   | Windows | `YouTubeSmartDownloader.exe` and the documents extracted from the ZIP |
   | Linux | The extracted folder `YouTubeSmartDownloader` |
   | macOS | The extracted folder `YouTubeSmartDownloader`, and `YouTubeSmartDownloader.app` if you moved it |

   If an update was interrupted, delete also `YouTubeSmartDownloader.ytsd-previous.exe` and the files `YouTubeSmartDownloader.ytsd-update-*.exe` next to the executable; with a renamed executable, they start with its name. On Linux, they do not end in `.exe`. There is no application installer, service, scheduled task or autorun entry to remove.
3. To remove the data of the application, delete only the folders called `YouTubeSmartDownloader` inside these ones:

   | Content | Windows | Linux | macOS |
   | --- | --- | --- | --- |
   | Preferences and last tool update errors. Keep them for a later version if you want | `%APPDATA%` | `~/.config` | `~/Library/Application Support` |
   | Cache of releases | `%APPDATA%` | `~/.cache` | `~/Library/Caches` |
   | Downloaded tools (yt-dlp, FFmpeg/ffprobe and Deno) and which copies you chose | `%LOCALAPPDATA%` | `~/.local/share` | `~/Library/Application Support` |

   To open them, write `%APPDATA%` or `%LOCALAPPDATA%` in File Explorer, or use **Go > Go to Folder** in Finder. On Linux, the variables `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and `XDG_DATA_HOME` replace those folders if you define them. On macOS, an earlier version can also have left preferences in `~/.config/YouTubeSmartDownloader`. The preferences and the tools of macOS share the folder in `~/Library/Application Support`: to keep only the preferences, do not delete `settings.json`. On WSL, the folders are inside the distribution, apart from the ones of Windows.

   Other installations of the tools are not affected. If you keep using the application without the downloaded ones, it returns to the first copy of each tool in PATH, or offers to download it.
4. On Linux, the interface copies its fonts to `~/.fonts`: `CustomTkinter_shapes_font.otf`, `Roboto-Medium.ttf` and `Roboto-Regular.ttf`. Delete them only if no other application uses them.
5. Downloaded videos, audio and subtitles are not deleted automatically. In your chosen download destination, you may separately remove `.ytsd-work`, `download-reports`, `.ytsd-video.txt`, `.ytsd-audio.txt` and `.ytsd-subtitles.txt`, and the `.ytsd-archive.txt`, `.ytsd-clips.txt`, `.ytsd-reports` and `download-report.json` of version 0.4.1 or earlier, if you no longer need them. Partial downloads cannot resume after deleting their work files. Removing the archive of the videos, the audio or the subtitles allows those downloads again; for the videos, remove also the two old files if they exist. Except `download-reports` and `.ytsd-reports`, these files may also be inside automatically created source subfolders. Preserve any media or reports you want to keep.

## Documents of an updated application

Updating the application replaces only its executable. The documents that you extracted with it, such as this one, stay in their old version. The current ones are in the package of each version in [GitHub Releases](https://github.com/ipeidro-source/youtube-smart-downloader/releases), and **About > Licenses** shows the license and the notices of the version in use.

## Recover the previous version after an interrupted update

During an update, the previous version stays next to the new one as `YouTubeSmartDownloader.ytsd-previous.exe` until the new one opens. If the computer turned off at that moment and the application is missing or does not open:

1. Open the folder of the application.
2. If `YouTubeSmartDownloader.exe` is there but does not open, delete it.
3. Rename `YouTubeSmartDownloader.ytsd-previous.exe` to `YouTubeSmartDownloader.exe`.

On Linux, both names are the same without `.exe`. On macOS, the application does not replace itself. If you had renamed the executable, both files start with your name. You can also download any version again from [GitHub Releases](https://github.com/ipeidro-source/youtube-smart-downloader/releases).

## External tools

yt-dlp, FFmpeg/ffprobe and Deno are separate programs and may be shared with other applications. The copies downloaded by this application are only its own and are removed in step 3. Other copies are not removed with the downloader. Uninstall them only if you no longer need them elsewhere.

If you installed a tool manually or with a package manager, use the uninstaller of that method. Restart open terminals and applications after changes to PATH. Do not remove unrelated packages or whole PATH entries without checking their ownership.

### Tools installed with winget by version 0.3.1 or earlier

Only on Windows, and only if you used one of those versions: they installed the tools with winget, and later ones do not. Inspect the exact packages first:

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

FFmpeg and ffprobe belong to the same package.
