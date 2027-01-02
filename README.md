# YouTube Smart Downloader

<p align="center"><img src="img/social-preview-github.jpg" alt="YouTube Smart Downloader — app for video, multi-language audio tracks and embedded subtitles" width="100%"></p>

**Download YouTube videos and playlists with the audio tracks and subtitles you choose.**

A free, open-source desktop application for Windows and Linux, with a preview for macOS. Powered by yt-dlp, FFmpeg and CustomTkinter.

[![Latest release](https://img.shields.io/github/v/release/ipeidro-source/youtube-smart-downloader)](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest)
[![CI](https://github.com/ipeidro-source/youtube-smart-downloader/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ipeidro-source/youtube-smart-downloader/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**[Download the latest release](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest)** · [Report an issue](https://github.com/ipeidro-source/youtube-smart-downloader/issues)

## Quick start
1. Download the file for your system from the [latest release](https://github.com/ipeidro-source/youtube-smart-downloader/releases/latest). It needs neither an installer nor Python.

   | System | File |
   | --- | --- |
   | Windows x64 | `YouTubeSmartDownloader.exe`, or the `Windows-x64.zip` with its documents |
   | Linux x64, checked on Ubuntu 24.04 | `Linux-x64.tar.gz` |
   | macOS with Apple Silicon, **only a preview** | `macOS-arm64-preview.zip` |

   The files have no signature that identifies their author, so Windows can ask you to confirm their origin and macOS blocks the application at first. See how to [install it on each system](docs/usage.md#install), also on WSL.
2. Launch the application. It needs yt-dlp, FFmpeg/ffprobe and Deno, which are external tools: if they are missing, it offers to download them from their GitHub releases, after showing versions and sizes, and keeps them in [your user folder](docs/usage.md#folders-of-the-application). If you already have them installed, it uses your copies and offers once to replace them with its own, which it can update. If updates are available, a notice lists them once per session and nothing changes unless you choose **Update now**. Only stable versions that have been public for at least three days are offered. **Tools** shows the copies in use: **Try latest** downloads the newest version of a tool without waiting those days, for example if YouTube downloads stop working, and **Go back** returns to the previous one. Nightly versions of yt-dlp are under **Show advanced**.
   The application also announces its own new versions at startup, and installs them only if you choose **Update now**. On macOS, it only links to their page. <!-- #127 --> See [Update the application](docs/usage.md#update-the-application). Version 0.4.2 and earlier ones have to be replaced by hand.
3. Paste a YouTube video/playlist URL or import a TXT file. Resolve ambiguous video/playlist links when prompted.
4. Choose audio languages and their order, preferred playback audio, optional subtitles, quality, MKV or MP4, destination and optional subfolder. Click Download.

## Features
- **Sources:** videos, playlists and your own lists in TXT files.
- **Audio:** several languages in one file, with regional variants (Spanish from Spain or Latin America, for example), order and playback default. Missing languages are reported, never replaced silently. You can also download only the audio, as one M4A or Opus file for each different track of the chosen languages, without converting it: the most compatible one or the one with the best quality.
- **Subtitles:** several embedded languages, published or, if you allow it, automatic. You can also download only the subtitles, as SRT files.
- **Quality and format:** best available, 1080p, 720p or 480p, in MKV or MP4. The output always includes video, except when you download only the audio or only the subtitles.
- **Fragments:** optional start and end for a video or for each line of a TXT list.
- **Browser impersonation:** imitates the network characteristics of a browser, to reduce rejected requests. It does not hide your IP address.
- **Safe and repeatable:** validates each file, never overwrites yours, resumes compatible work and skips what is already downloaded.

See the [usage guide](docs/usage.md) for TXT lists, time formats, language variants, results and common problems.

## Development
See [Development](docs/development.md) for the environment, validation commands, CI and releases.

## Documentation
- [Usage guide](docs/usage.md)
- [Product scope and requirements](docs/product-requirements.md)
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
