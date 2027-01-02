The design of the update is in the archived Change [`update-application-from-github`](https://github.com/ipeidro-source/youtube-smart-downloader/blob/main/openspec/changes/archive/2026-12-29-update-application-from-github/design.md). This document only has what changes. The steps, their order, their limits and their recovery are the same code for both systems.

## Linux

### Download and package

- The file is `YouTubeSmartDownloader-X.Y.Z-Linux-x64.tar.gz`, verified with `SHA256SUMS.txt`. Its names and structure are defined in `support-linux-and-macos`.
- It is downloaded next to the executable, like on Windows, which proves the write permission and the same volume. Once verified, the member `YouTubeSmartDownloader/YouTubeSmartDownloader` is extracted to another file there, and the package is deleted.
- The extraction uses the function of the tools (#125): a normal file with the exact name and a maximum size. No other member is written.
- The new file gets the permissions of the current executable, always with permission to run for the user.

### Names

The temporary files keep their pattern, with the extension of the executable only if it is `.exe`: on Linux, `<name>.ytsd-previous` and `<name>.ytsd-update-<random>`. The complete name is used, because a name such as `ytsd-0.6` has a dot but no extension. The cleaning deletes only those patterns, including a package that was not finished.

### Replacement

- Linux also allows renaming an executable in use, and deleting it. The order of Windows is kept although it is not always necessary.
- The one-file executable also reads its modules from its own file on Linux, so the rule of not importing anything after the first renaming stays.
- A symbolic link is resolved at the start: the real file is replaced, and the link is still valid.
- The new version starts in its own session, so closing the terminal of the earlier one does not end it.

### Other windows

`instances.lock` keeps its 65 bytes. On Linux they are locked with `fcntl.lockf`, without waiting. The system releases them at the end of the process.

- These locks belong to the process, and closing any descriptor of the file releases all of them. So the file is opened only once in each process.
- "Already locked" can arrive as two different errors, `EACCES` and `EAGAIN`.
- If the disk of the home folder does not support locks, the instances are unknown, and the application works but does not update itself, as today.

### Messages

The text about Windows or the antivirus is only for Windows. On Linux, it says that the system may not allow running the file, for example because of its folder.

## macOS

- "It can look for versions" and "it can replace itself" become two separate questions. macOS only answers yes to the first one.
- The eligible file is `YouTubeSmartDownloader-X.Y.Z-macOS-arm64-preview.zip`. A release without it is not announced there.
- Replacing a `.app` without a signature would mean moving a complete folder and passing the protection of macOS again. The owner has accepted that it is not done.

| Alternative | Why not |
|---|---|
| No notice | The preview needs corrections more than the other systems, and its users would not know that they exist |
| Open the download directly | The page also says what is new and how to authorize the application |

## Versions of Windows already installed

Version 0.5.0 looks for an immutable release with `YouTubeSmartDownloader.exe` and `SHA256SUMS.txt`, and finds its line by the file name. More files and more lines do not affect it. A test keeps the rules of 0.5.0 as a fixed example and checks them against the names of the new release.

## Relation with other Changes

Only this one changes `application-update`. It needs the packages of `support-linux-and-macos` and the extraction of `manage-tools-on-linux-and-macos`.

The purpose of `application-update` only names the Windows executable. A delta cannot change it, so the consolidation corrects that line by hand.
