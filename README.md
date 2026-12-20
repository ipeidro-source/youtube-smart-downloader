# YouTube Smart Downloader

<p align="center"><img src="img/social-preview-github.jpg" alt="YouTube Smart Downloader — Windows app for video, multi-language audio tracks and embedded subtitles" width="100%"></p>

**Download YouTube videos and playlists with the audio tracks and subtitles you choose.**

A free, open-source Windows desktop application powered by yt-dlp, FFmpeg and CustomTkinter.

[![Latest release](https://img.shields.io/github/v/release/ipeidro-source/youtube-smart-downloader)](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest)
[![CI](https://github.com/ipeidro-source/youtube-smart-downloader/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ipeidro-source/youtube-smart-downloader/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**[Download the latest Windows release](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest)** · [Report an issue](https://github.com/ipeidro-source/youtube-smart-downloader/issues)

## Quick start
1. Download and extract the Windows x64 portable ZIP, or use the standalone EXE. No Python installation is needed for the executable. It is unsigned; SmartScreen may prompt you to verify its origin.
2. Launch the application. Follow startup checks for yt-dlp, FFmpeg/ffprobe and Deno, which are external tools. Install manually or confirm winget installation when available. Restart after PATH changes. If updates are available, a notice lists them once per session and nothing changes unless you choose **Update now**; packages pinned in winget are left alone. **Tools** shows notices about them and, under **Show advanced**, which yt-dlp is in use and where it comes from. If downloads fail because winget does not have a recent enough yt-dlp, **Try latest** downloads the official release from GitHub after confirmation, checks it and uses it only in this application; **Go back** returns to the previous one. Nightly versions are under **Show advanced**.
3. Paste a YouTube video/playlist URL or import a TXT file. Resolve ambiguous video/playlist links when prompted.
4. Choose audio languages and their order, preferred playback audio, optional subtitles, video quality, MKV or MP4, destination and optional subfolder. Click Download.

## Tracks and formats
MKV is the default. MP4 also supports multiple selected audio and embedded subtitle tracks; necessary container conversions are performed. Choose best available, 1080p, 720p or 480p. Missing languages are reported; skip or explicitly enabled original-audio fallback applies when none of the requested audios is available. Regional selection is strict; language evidence comes from metadata, not speech recognition. Published subtitles take precedence over optional automatic captions. Output always includes video; audio-only downloads are not currently supported.

## TXT queues and fragments
Import UTF-8 files (BOM accepted), one individual YouTube video URL per line. Blank lines and lines beginning with `#`, `;` or `]` are ignored. Invalid lines and duplicates are presented for review. Playlists and ambiguous links are not accepted in TXT queues.

```text
https://www.youtube.com/watch?v=abcdefghijk
https://www.youtube.com/watch?v=abcdefghijk;01:30;03:00
https://www.youtube.com/watch?v=abcdefghijk;01:30;
```

Individual videos and TXT entries support optional whole-second ranges (`90`, `01:30`, `01:02:30`). Blank start means zero; blank end means source end. URL time parameters are not used. Different ranges of one video can coexist. Fast cuts are approximate; playlists always download whole videos.

## Local files and preferences
Choose a destination and optionally a source-named subfolder. Existing media is never overwritten. Session JSON reports and archives remain local. Compatible partial work may be reused on retry. Archives distinguish whole videos and fragments, not quality or track variants; use a different destination for another variant. Preferences are stored in `%APPDATA%/YouTubeSmartDownloader/settings.json`. See [current limitations](docs/project-status.md) and [uninstallation](docs/UNINSTALL.md) for details.

## Development
Python 3.11+; Windows is the supported desktop platform.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -e ".[dev]"
python -m youtube_smart_downloader
pytest -q
ruff check .
ruff format --check .
python -m mypy
```

Media integration tests require yt-dlp, FFmpeg and ffprobe on PATH and use local synthetic media. Windows GUI tests require Windows. Build and verify the portable executable locally:

```powershell
python scripts/build_windows.py
python scripts/check_windows_exe.py
python scripts/smoke_windows.py
python scripts/package_release.py
```

These commands do not publish releases. CI uses conservative change detection: listed general documents skip the test matrix and executable build; OpenSpec changes validate the approved schema, Specifications and active Changes. Distributed notices, code, tests, tooling and unknown files run the full Windows Python 3.11–3.13 / Ubuntu 24.04 Python 3.12 matrix and Windows distribution checks. Manual runs, reusable calls and releases always run full validation. The stable `CI result` check verifies required jobs and intentional skips. See [CI policy and branch-protection migration](docs/architecture.md#ci-validation). Releases require a matching version tag on a commit integrated into main and successful full validation.

## Documentation
- [Architecture](docs/architecture.md)
- [Current project status and limitations](docs/project-status.md)
- [Agent instructions](AGENTS.md)
- [Product Specifications](openspec/specs/)
- [Privacy](docs/PRIVACY.md)
- [Third-party notices](docs/THIRD_PARTY.md)
- [Uninstallation](docs/UNINSTALL.md)
- [Icon sources](assets/README.md)

Download only content you have the rights or permission to acquire. Not affiliated with YouTube or Google. Author and copyright holder: ipeidro. [MIT license](LICENSE).
