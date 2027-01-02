## Files of each system

| Tool | Windows x64, as today | Linux x64 | macOS arm64 |
|---|---|---|---|
| yt-dlp, stable and nightly | `yt-dlp.exe` | `yt-dlp_linux` | `yt-dlp_macos` |
| Deno | `deno-x86_64-pc-windows-msvc.zip` | `deno-x86_64-unknown-linux-gnu.zip` | `deno-aarch64-apple-darwin.zip` |
| FFmpeg and ffprobe | `ffmpeg-<version>-win64-gpl-shared-<branch>.zip` | `ffmpeg-<version>-linux64-gpl-<branch>.tar.xz` | `ffmpeg-<version>-macos-arm64.tar.gz` |

- The files of yt-dlp are in its [documentation](https://pypi.org/project/yt-dlp/): the Linux one needs glibc 2.17 and the macOS one is universal, from macOS 10.15. Both are published in the same `SHA2-256SUMS`.
- BtbN [says](https://github.com/BtbN/FFmpeg-Builds) that its Linux builds need glibc 2.28 and Linux 4.18. Ubuntu 24.04 satisfies it.
- Checked in #123 on 2027-01-02, with these releases:

| File | Size | Content | Checksum |
|---|---|---|---|
| `deno-x86_64-unknown-linux-gnu.zip`, v2.9.10 | 43 MB | Only `deno` | `<file>.sha256sum`, with the checksum and the name, not the format of the Windows one |
| `deno-aarch64-apple-darwin.zip`, v2.9.10 | 40 MB | Only `deno` | The same |
| `ffmpeg-n9.1-71-g6642cd76fc-linux64-gpl-9.1.tar.xz` | 65 MB | A root folder with `LICENSE.txt` and `bin/` | `checksums.sha256`, as on Windows |
| `ffmpeg-9.1-macos-arm64.tar.gz` | 85 MB | `ffmpeg-9.1-macos-arm64`, `ffprobe-9.1-macos-arm64` and the one of ffplay, without folders | `SHA256SUMS.txt`, with `./` before the name |

- The programs are stored as `yt-dlp`, `deno`, `ffmpeg` and `ffprobe`, whatever their published name.
- A checksum line is valid for the exact name of the file, with or without `./` before it. No other path is accepted.
- The FFmpeg of Linux reports `n9.1-71-g6642cd76fc-20270101`, like the Windows one.
- The releases of the FFmpeg for Linux and Windows are not immutable, as until now.

## Address of FFmpeg for Linux and Windows

GitHub redirects `BtbN/FFmpeg-Builds` to `FFmpeg-Builds/FFmpeg-Builds`. Version 0.5.0 follows that redirection and still works. Who controls the new organization is not confirmed by BtbN. In favor: a [change merged in mpv](https://github.com/mpv-player/mpv/pull/18791) on 2026-11-09 says that the project moved to its own organization.

| Option | For | Against |
|---|---|---|
| **New address (proposed)** | The confirmation shows where the files really come from, and nothing depends on the redirection | It accepts by name an organization without a confirmation of BtbN |
| Old address | No change | It downloads the same files from the same organization, but shows another name. If somebody creates a repository with the old name, the origin changes without notice |

Neither one avoids trusting that organization; only another source would. In both cases the SHA-256 comes from the same release.

## FFmpeg for macOS

Measured in #123 on a GitHub runner with macOS 15.8 and arm64, with versions 8.1.4 and 9.1. Version 9.1 gives the same results on macOS 26, and passes the 125 integration tests on both:

| | `jauderho/ffmpeg4apple` (proposed) | `shaka-project/static-ffmpeg-binaries` |
|---|---|---|
| Programs | ffmpeg and ffprobe, static, GPL v3 | ffmpeg and ffprobe |
| HTTPS, libx264 and AAC | Yes | Not relevant, because of the next row |
| DASH, needed by the temporal ranges | Yes | No |
| Checksum | SHA-256, in `SHA256SUMS.txt` | Only MD5 |
| Immutable releases | Since 9.1, of 2026-11-20 | No |
| Trust | Personal repository of July 2026, with very little use | Known project |

**What the verification proves.** The SHA-256 and the immutable release detect a damaged file or one changed after its publication. They do not protect from somebody who controls that account and publishes a new version. The waiting period only gives time for others to notice it, and with so few users it is less likely that they do.

- The tag is the version without `n`, such as `9.1`. The programs report `<version>-jauderho/ffmpeg4apple`, and that complete text is required.
- The releases are not in the order of their versions, so the highest version is chosen, not the last one published. The application already does it.
- Only immutable releases are eligible, as for the application itself. Today that leaves 9.1.
- The file also has ffplay, which is not extracted.
- It is 85 MB, within the current limit.

**Version of macOS.** The programs declare macOS 26 as their minimum, but 9.1 also works on 15.8. The application does not compare versions of the system: the first run decides. A program could start and fail later in a function that the system does not have; then the download of that video fails with its reason. The documentation says that macOS 26 is the minimum supported.

**Certificates.** FFmpeg 9 verifies the HTTPS servers by default, and this build does not find the certificates of macOS. The temporal ranges would fail, because FFmpeg reads them directly.

- On macOS, the external tools receive `SSL_CERT_FILE=/etc/ssl/cert.pem`, the file of the system, unless the user has already defined that variable. It also reaches the FFmpeg that yt-dlp starts.
- It was tested in #123 on macOS 15: HTTPS works, and a self-signed certificate is still rejected. On macOS 26, HTTPS also fails without certificates and works when they are given, but not yet with this variable: the test of the implementation covers it. The verification is never turned off.
- On Linux it is not necessary: on Ubuntu 24.04, the build of BtbN reads HTTPS without changes, also a range started by yt-dlp.

| Alternative | Why not |
|---|---|
| Refuse to download it before macOS 26 | It has been seen to start on 15.8, and the first run already detects the clear failures |
| Build our own FFmpeg | The project would have to maintain it and publish its corrections |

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

- ZIP, `tar.xz` and `tar.gz` share the rules: names allowed by a list, no absolute path or `..`, no repetition, all the expected programs and a total size. In a `tar` file, an expected file also has to be a normal file. Other entries, such as the links of the documentation, are ignored.
- The size is checked while the content is read, because the one declared in an archive is not reliable.
- Each file is written by the application and not with `extractall`, so neither the owner nor the permissions of the archive are used. Programs get permission `0755` and the rest `0644`.

### macOS

- Files that the application downloads do not have the quarantine mark that a browser adds, so they can run without authorizing each one. This has to be confirmed in CI with the packaged application; the first run of each tool detects it in any case.
- A program for arm64 needs at least an ad hoc signature. Nothing is signed or changed by the application, because that would change its SHA-256. The ones of `ffmpeg4apple` have it.

### Homebrew

The `PATH` of an application opened from Finder does not include `/opt/homebrew/bin`. Looking there would be a new rule for one system, and the managed copies solve the need. A user who opens the application from a terminal gets their own PATH.

### Integrity

The SHA-256 of every file is checked before each use, as today. macOS can create `.DS_Store` in a folder that the user opens; it is added to the files that are ignored, like `desktop.ini` on Windows.

## Relation with other Changes

Only this one changes `tool-management`. `support-linux-and-macos` goes first, because it decides the folders and restores the environment of the external programs in the packaged application.
