## Verified

In version 0.5.0 without changes, on Ubuntu 24.04 with a virtual screen:

- The tests pass, except the one of the language list, which only runs on Windows. The window opens, and a test executable made with PyInstaller starts.
- `safe_name` limits the title to 100 characters. 100 Japanese characters are 300 bytes, and Linux admits 255 in a name, so the publication fails.
- `publish_file` uses a hard link outside Windows. exFAT and FAT do not have them.
- `ProcessRunner.stop_tree` returns without doing anything if the parent has ended.

Nothing has been run on macOS yet: #123 does it.

From the documentation of PyInstaller ([common issues](https://pyinstaller.org/en/latest/common-issues-and-pitfalls.html), [changes](https://pyinstaller.org/en/stable/CHANGES.html)):

- On Linux, the packaged application receives a modified `LD_LIBRARY_PATH`, and the original one is in `LD_LIBRARY_PATH_ORIG`. Programs that it starts would load its libraries.
- A `.app` opened from Finder receives a minimal `PATH`.
- Version 7 will not allow a `.app` made in one-file mode.

## Decisions

### Folders

| | Windows, as today | Linux | macOS |
|---|---|---|---|
| Preferences and last update error | `%APPDATA%` | `$XDG_CONFIG_HOME`, or `~/.config` | `~/Library/Application Support` |
| Caches of releases | `%APPDATA%` | `$XDG_CACHE_HOME`, or `~/.cache` | `~/Library/Caches` |
| Managed tools and instances | `%LOCALAPPDATA%` | `$XDG_DATA_HOME`, or `~/.local/share` | `~/Library/Application Support` |
| Default destination | `~/Downloads` | `XDG_DOWNLOAD_DIR` of `user-dirs.dirs`, or `~/Downloads` | `~/Downloads` |

- Always inside a folder called `YouTubeSmartDownloader`, except the destination. One function with a table decides them.
- An XDG variable with a relative path is ignored, as its specification says.
- `user-dirs.dirs` is read as text and never executed. Only an absolute path or one that starts with `$HOME/` is valid. If it is the home folder itself, which means that there is none, `~/Downloads` is used.
- Who already ran the source code on Linux or macOS has preferences in `~/.config`. If there are none in the new place, those are read and saved in the new one; the old file is not deleted.
- macOS shows `~/Downloads` translated, but its real name is always that one.

### Names

The characters and reserved names of Windows are still avoided on the three systems. Without that, a file could not be copied to a Windows computer or to a USB drive.

On Linux and macOS, the complete name, with its position, video identifier, range, language and extension, has 255 bytes in UTF-8 at most. Only the title is shortened, always by whole characters. On Windows the limit is in characters, and applying this one too would change names that the application uses to recognize a file already in the folder.

### Publication without hard links

The hard link is still the first option outside Windows, because it is atomic and never replaces a file. Only if the disk does not support it, the application creates the final name empty, in the exclusive mode that fails if it exists, and then replaces its own empty file with the finished one. If that fails, it deletes the empty file and keeps the work.

| Alternative | Why not |
|---|---|
| Check that the name is free and rename | Another program can create the file between both steps, and it would be lost |
| Exclusive renaming of each system | It needs calls that Python does not offer, different on Linux and macOS, and not every disk supports them |
| Exclusive copy | An interruption leaves an incomplete file with the final name, and it needs twice the space |

Accepted limit: if the computer stops between both steps, an empty file can remain. It is not recorded as downloaded, and the next attempt says that the file already exists.

### Processes

Outside Windows, each program starts in its own group. The whole group is stopped at the end, also if the program itself has ended. A group that no longer exists is not an error. Windows does not change.

### Programs of the system

The packaged application restores the original `LD_LIBRARY_PATH` of its own process when it starts, or removes it if there was none. Its libraries are already located, so this does not affect it, and every program that it starts afterwards, including the browser, gets the environment of the user. It is one place instead of one for each call.

`webbrowser` tells whether it found a browser. If not, a message shows the address.

### Interface

- The list of languages uses the font of the theme instead of one that only exists on Windows.
- The wheel has different events on each system, and they are all handled in one function.
- On macOS, Quit in the menu and Command+Q end the process without the usual questions unless the application handles them. They do the same as closing the window.
- The `.ico` icon is only for Windows; the PNG one is for all of them. The `.app` has its own one, made from the same image.

### Packages

| System | File | Content |
|---|---|---|
| Windows x64 | `YouTubeSmartDownloader.exe` and `YouTubeSmartDownloader-X.Y.Z-Windows-x64.zip` | As today |
| Linux x64 | `YouTubeSmartDownloader-X.Y.Z-Linux-x64.tar.gz` | A folder `YouTubeSmartDownloader` with the executable `YouTubeSmartDownloader` and the documents |
| macOS arm64 | `YouTubeSmartDownloader-X.Y.Z-macOS-arm64-preview.zip` | A folder `YouTubeSmartDownloader` with `YouTubeSmartDownloader.app` and the documents |

- The folder has no version, because the application can update its executable inside it.
- The Linux executable is not published alone: a browser would save it without permission to run.
- One `SHA256SUMS.txt` covers all the files. `PROVENANCE.json` keeps its current fields and adds the tools used in each system.
- The ZIP of macOS keeps links and permissions; without them the signature is not valid. The signature is the ad hoc one that PyInstaller adds: an arm64 program cannot run without any, but it does not identify an author and does not avoid the warnings of macOS.
- If one package fails, nothing is published, as today.
- The notices are made in each system from what it includes, because Python and its libraries are not the same.
- The scripts of Windows that serve for the three systems lose `windows` in their name.

### Limits to document in #122 and #9

- Linux distributions other than Ubuntu 24.04 can work, but are not checked. WSL does not represent the window manager, the scaling or the disks of a Linux desktop.
- macOS blocks a downloaded application without notarization. In [tests with macOS 26.6](https://eclecticlight.co/2026/08/11/how-can-you-run-code-that-hasnt-been-notarised/), it did not open without changing security settings.

## Relation with other Changes

`manage-tools-on-linux-and-macos` only changes `tool-management`, and `update-application-on-linux` only `application-update`. No requirement is in two Changes. #124 goes before both, and #126 before #127.

The purpose of `desktop-interface` says "Windows desktop interface". A delta cannot change it, so the consolidation corrects that line by hand.
