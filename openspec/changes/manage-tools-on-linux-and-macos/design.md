## Files of each system

| Tool | Windows x64, as today | Linux x64 | macOS arm64 |
|---|---|---|---|
| yt-dlp, stable and nightly | `yt-dlp.exe` | `yt-dlp_linux` | `yt-dlp_macos` |
| Deno | `deno-x86_64-pc-windows-msvc.zip` | `deno-x86_64-unknown-linux-gnu.zip` | `deno-aarch64-apple-darwin.zip` |
| FFmpeg and ffprobe | `ffmpeg-<version>-win64-gpl-shared-<branch>.zip` | `ffmpeg-<version>-linux64-gpl-<branch>.tar.xz` | Pending: #123 |

- The files of yt-dlp are in its [documentation](https://pypi.org/project/yt-dlp/): the Linux one needs glibc 2.17 and the macOS one is universal, from macOS 10.15. Both are published in the same `SHA2-256SUMS`.
- BtbN [says](https://github.com/BtbN/FFmpeg-Builds) that its Linux builds need glibc 2.28 and Linux 4.18. Ubuntu 24.04 satisfies it.
- The names of the Deno and BtbN files for Linux and macOS, their sizes and the format of their checksums have not been checked against a current release. The implementation does it first. If one is different, it changes this table and not the behavior, except a source or variant that does not exist, which goes back to the owner.

## Decisions

### One table

Each `Distribution` gets, for each system, its file, its programs, the files to extract and the checksum file. The rest of the code asks that table. `windows_supported()` is replaced by "there are files for this computer", which is the system and the architecture of the running process. On Windows the architecture is still not checked, as today.

### FFmpeg for Linux

| Variant | For | Against |
|---|---|---|
| **Static (proposed)** | Two files. The extraction does not need folders or links | A larger download and more space, because the libraries are in both programs |
| With separate libraries, as on Windows | Smaller | Its libraries are links in another folder that the programs look for by relative path, so the extraction would have to create links and folders from an archive |

The extraction never creates links in any system. The limits of 300 MB for the download and 800 MB unpacked stay; if the static variant exceeded them, the owner decides.

### Extraction

- ZIP and `tar.xz` share the rules: names allowed by a list, no absolute path or `..`, no repetition, all the expected programs and a total size. In a `tar.xz`, an expected file also has to be a normal file. Other entries, such as the links of the documentation, are ignored.
- The size is checked while the content is read, because the one declared in an archive is not reliable.
- Each file is written by the application and not with `extractall`, so neither the owner nor the permissions of the archive are used. Programs get permission `0755` and the rest `0644`.

### macOS

- Files that the application downloads do not have the quarantine mark that a browser adds, so they can run without authorizing each one. This has to be confirmed on the CI runner with the packaged application; the first run of each tool detects it in any case.
- A program for arm64 needs at least an ad hoc signature. Nothing is signed or changed by the application, because that would change its SHA-256: a source whose programs are not signed is not suitable.

### Homebrew

The `PATH` of an application opened from Finder does not include `/opt/homebrew/bin`. Looking there would be a new rule for one system, and the managed copies solve the need. A user who opens the application from a terminal gets their own PATH.

### Integrity

The SHA-256 of every file is checked before each use, as today. macOS can create `.DS_Store` in a folder that the user opens; it is added to the files that are ignored, like `desktop.ini` on Windows.

## Relation with other Changes

Only this one changes `tool-management`. `support-linux-and-macos` goes first, because it decides the folders and restores the environment of the external programs in the packaged application.
