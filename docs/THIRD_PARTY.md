# Third-party components and license notices

The application source and original project assets are MIT licensed, copyright (c) 2026 ipeidro. Upstream components retain their respective licenses. Each build writes the full license texts of the components that it really includes in `THIRD_PARTY_NOTICES.txt`, embeds that file and the application license inside the application, and adds readable copies to its package. So that file is different on Windows, Linux and macOS, and this document describes the three. `THIRD_PARTY_COMPONENTS.json` records the included Python packages with their versions, and the libraries; it is not a complete SBOM or an inventory of every dynamically loaded operating-system library.

## Components of the packages

| Component | License / notices | Role |
| --- | --- | --- |
| Python and standard library | PSF license and included third-party terms | Embedded interpreter; the build that uv installs on each system ([python-build-standalone](https://github.com/astral-sh/python-build-standalone)); its complete `LICENSE.txt` is copied from the build installation, and the terms of the software that Python incorporates are added |
| bzip2, Expat, libffi, mpdecimal, XZ and zlib | Their own permissive licenses | Libraries of the Python modules |
| libuuid, on Linux and macOS | BSD-3-Clause | Library of a Python module |
| libX11, libXau, libxcb, libXft, libXrender and Fontconfig, on Linux | MIT, X11 and similar licenses | Libraries of Tk for the screen and its fonts |
| FreeType, on Linux | FreeType License | Library of Tk for the fonts; Pillow has its own copy |
| Tcl/Tk | Tcl/Tk permissive license | Tkinter runtime, native list controls and language popup windows; the upstream terms of both are included |
| CustomTkinter | MIT | UI and shapes font; its installed `LICENSE` is authoritative despite the inconsistent `License` field in version 6.0.0's package metadata |
| Roboto Regular and Medium | Apache-2.0; copyright 2011 Google Inc. All Rights Reserved. | Fonts included by CustomTkinter; license also identified in the fonts' name tables |
| darkdetect | BSD-3-Clause | Theme detection |
| packaging | Apache-2.0 OR BSD-2-Clause | Version handling; both license alternatives are retained |
| Pillow and bundled native dependencies | MIT-CMU plus the full upstream wheel notices | Image support imported by CustomTkinter; the wheel's license includes its native libraries' terms |
| typing_extensions | PSF-2.0 | Compatibility helpers, where collected |
| PyInstaller bootloader and runtime hooks | GPL-2.0-or-later WITH Bootloader-exception | Packaging runtime; the complete license and distribution exception are retained |
| OpenSSL 3 | Apache-2.0 | Runtime libraries from the Python installation; upstream license retained |
| Microsoft Windows runtime libraries, on Windows | Microsoft runtime distribution terms | System/runtime dependencies supplied with Windows or the Python distribution; not claimed as project-owned OSS |

The FreeType code in Pillow and, on Linux, in Tk is used under the FreeType License option: portions of this software are copyright The FreeType Project (https://freetype.org). All rights reserved. Its other native-library notices remain in the complete Pillow wheel license. Python's distribution notices cover additional interpreter components, including libffi, compression and other standard-library dependencies.

The Linux package does not include libgcc, libstdc++ and zlib of the computer that builds it: Pillow uses the ones of the system. `scripts/third_party.py` finds the components from the files that PyInstaller collects. The build fails if one of them is unknown or its license text is missing. The libraries inside each library of Python are in a table of that script, from the metadata that python-build-standalone publishes, so a new version of Python requires renewed review, and so do changes to fonts or bundling. Build only with a trusted Python installation.

## Tools downloaded separately

The application does not bundle or re-sign [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg/ffprobe](https://ffmpeg.org/legal.html) or [Deno](https://github.com/denoland/deno). Their actual releases and optional dependencies have their own notices and licenses. On request, and after confirmation, the application downloads these official files from GitHub to the user's computer. They are unmodified, are not part of this distribution and keep their own terms.

| Tool | Published by | License |
| --- | --- | --- |
| yt-dlp | [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp/releases), or [yt-dlp/yt-dlp-nightly-builds](https://github.com/yt-dlp/yt-dlp-nightly-builds/releases) if the user chooses it | Unlicense; its official executables include GPLv3+ components |
| Deno | [denoland/deno](https://github.com/denoland/deno/releases) | MIT |
| FFmpeg and ffprobe, on Windows and Linux | [FFmpeg-Builds/FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases), the address to which GitHub redirects the builds of BtbN linked by ffmpeg.org; `win64-gpl-shared` variant on Windows and `linux64-gpl` on Linux | GPL; the `LICENSE.txt` of the build is kept next to the programs |
| FFmpeg and ffprobe, on macOS | [jauderho/ffmpeg4apple](https://github.com/jauderho/ffmpeg4apple/releases), a personal repository; only its immutable releases. They declare macOS 26 as their minimum | GPL v3; the download does not include its text |

The SHA-256 of each file is compared with the checksum published in the same release, which proves integrity but not authorship: it does not protect from somebody who controls the account that publishes it. The application asks GitHub for new releases at startup; see [Privacy](PRIVACY.md).

## Sources of supplementary texts

- Roboto: https://github.com/googlefonts/roboto/blob/main/LICENSE (Apache-2.0; the same standard text is also distributed by packaging).
- CPython, bzip2, Expat, Fontconfig, FreeType, libffi, libuuid, libX11, libXau, libxcb, libXft, libXrender, mpdecimal, XZ and zlib: the `licenses` folder of the complete archives of [python-build-standalone 20261211](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211).
- Tcl: https://github.com/tcltk/tcl/blob/core-8-6-branch/license.terms, the same text as in python-build-standalone. Tk: https://github.com/tcltk/tk/blob/core-9-0-branch/license.terms, the same text as in version 8.6.
- OpenSSL: https://github.com/openssl/openssl/blob/master/LICENSE.txt, the same text in every version 3.
- Other texts are read directly from the installed package distributions and the Python installation, without network access during the build.
