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
2. Launch the application. It needs yt-dlp, FFmpeg/ffprobe and Deno, which are external tools: if they are missing, it offers to download them from their GitHub releases, after showing versions and sizes, and keeps them in `%LOCALAPPDATA%\YouTubeSmartDownloader\tools`. If you already have them installed, it uses your copies and offers once to replace them with its own, which it can update. If updates are available, a notice lists them once per session and nothing changes unless you choose **Update now**. Only stable versions that have been public for at least three days are offered. **Tools** shows the copies in use: **Try latest** downloads the newest version of a tool without waiting those days, for example if YouTube downloads stop working, and **Go back** returns to the previous one. Nightly versions of yt-dlp are under **Show advanced**.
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
Choose a destination and optionally a source-named subfolder. Existing media is never overwritten. Session JSON reports and archives remain local. Compatible partial work may be reused on retry. Archives distinguish whole videos and fragments, not quality or track variants; use a different destination for another variant. Preferences are stored in `%APPDATA%/YouTubeSmartDownloader/settings.json`. See [current limitations](docs/status.md) and [uninstallation](docs/UNINSTALL.md) for details.

## Development
See [Development](docs/development.md) for the environment, validation commands, CI and releases.

## Documentation
- [Architecture](docs/architecture.md)
- [Development](docs/development.md)
- [Current status and limitations](docs/status.md)
- [Agent instructions](AGENTS.md)
- [Security policy](SECURITY.md)
- [Product Specifications](openspec/specs/)
- [Privacy](docs/PRIVACY.md)
- [Third-party notices](docs/THIRD_PARTY.md)
- [Uninstallation](docs/UNINSTALL.md)
- [Icon sources](assets/README.md)

Download only content you have the rights or permission to acquire. Not affiliated with YouTube or Google. Author and copyright holder: ipeidro. [MIT license](LICENSE).
