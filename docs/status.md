# Project status

## Current baseline
Application version 0.4.0. Published builds and their notes are in [GitHub Releases](https://github.com/ipeidro-source/youtube-smart-downloader/releases).

## Current product
Windows portable downloader for individual YouTube videos, playlists and reviewed TXT queues. Supports multiple audio and subtitle languages, preferred playback audio, MKV/MP4, video quality selection, optional fragments for individual/TXT requests, conditional resumption, local archives/reports, persistent preferences and confirmed external tool maintenance. The [product requirements](product-requirements.md) define the scope and the consolidated Specifications the behavioral baseline.

## Operational limitations
- Windows desktop is supported; Linux CI covers shared logic, not a supported Linux distribution. Executable is unsigned. External yt-dlp, FFmpeg/ffprobe and Deno are not bundled.
- The application downloads and updates its tools only from GitHub and only on Windows x64. Failures of update discovery leave the status unknown. Working copies installed by the user remain usable, but are not updated.
- The SHA-256 of a tool is published by the same release, so it does not protect from a compromised upstream account. The waiting period of three days reduces that risk.
- winget maintenance is kept in the code but disabled in every build. Without it there is no equivalent of its pins to hold back a version.
- Language evidence is extractor metadata, not speech recognition. Incorrect upstream labels cannot be reliably detected. Caption availability and automatic-caption quality depend on YouTube. Playback behavior and codec compatibility vary by player. Structural checks are not complete decoding tests.
- There is no sign-in or cookie import, so videos that need an account, such as private ones, are not available. Impersonation does not hide the IP address.
- YouTube does not publish its limits. The configurable waits reduce the blocks but do not avoid them, and they are recognized by the messages of yt-dlp. A video published without a subtitle that YouTube did not deliver is recorded as downloaded ([#47](https://github.com/ipeidro-source/youtube-smart-downloader/issues/47)).
- Active live streams, combined-only media and audio-only output are outside current capabilities. Fast fragments are approximate; playlists are whole-video only.
- If YouTube offers the best eligible resolution or frame rate only as HLS, merging it can fail; the error includes the reason given by FFmpeg.
- A video that loses a part of its video or audio fails instead of being published with a gap. In a temporal range, this depends on the messages of FFmpeg: a part whose connection is reset before its end is not detected, and the range is published with a gap. A range can also fail because of a part next to it. Work that version 0.4.0 or an earlier one left with a gap can still be resumed and published.
- Resume requires compatible work and destination. Changed source titles or TXT names can change subfolders; use the previous folder with automatic subfolders disabled when appropriate. Older partial layouts are not automatically migrated. Expired media URLs require retry with fresh metadata.
- Archive entries do not distinguish quality, container or track variants, and do not certify existing files. Separate destinations are needed for variants. Concurrent instances writing to one destination are not a supported coordinated workflow. Disk space/permissions may prevent report persistence.
- No separate opt-out for startup update discovery. See [privacy](PRIVACY.md). Use only supported YouTube sources and content you have permission to download.

## Next step
The repository follows [engineering-standards](https://github.com/ipeidro-source/engineering-standards) v1.5.0 ([decision 0001](decisions/0001-adopt-engineering-standards.md)). Version 0.4.0 downloads yt-dlp, Deno and FFmpeg/ffprobe from GitHub instead of using winget ([#21](https://github.com/ipeidro-source/youtube-smart-downloader/issues/21)). The reasons are in the archived Change [`manage-tools-from-github`](../openspec/changes/archive/2026-12-26-manage-tools-from-github/design.md). Version 0.3 cannot read the new state of yt-dlp, so going back to it requires choosing yt-dlp again. Version 0.4.0 also avoids HLS video when there is a direct format, explains merge failures and missing audio languages ([`fix-hls-merge-and-audio-reason`](../openspec/changes/archive/2026-12-27-fix-hls-merge-and-audio-reason/design.md)), and handles the limits of YouTube with configurable waits in a new window of advanced settings ([`handle-youtube-limits`](../openspec/changes/archive/2026-12-27-handle-youtube-limits/design.md)).

Pending work and debt are tracked in [GitHub Issues](https://github.com/ipeidro-source/youtube-smart-downloader/issues); this document is not a backlog. General-purpose post-download transformations remain outside product scope.
