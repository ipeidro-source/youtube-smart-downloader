# Project status

## Current baseline
Application version 0.2.0; audited main commit `e032e9d45027668d0bc4711d06dbd769768ff739`. Release v0.2.0 was published on 2026-11-13. The [CI run for the audited commit](https://github.com/ipeidro-source/youtube-smart-downloader/actions/runs/43503315863) completed successfully. This is historical evidence, not a new test execution.

## Current product
Windows portable downloader for individual YouTube videos, playlists and reviewed TXT queues. Supports multiple audio and subtitle languages, preferred playback audio, MKV/MP4, video quality selection, optional fragments for individual/TXT requests, conditional resumption, local archives/reports, persistent preferences and confirmed external tool maintenance. Consolidated Specifications define the behavioral baseline.

## Operational limitations
- Windows desktop is supported; Linux CI covers shared logic, not a supported Linux distribution. Executable is unsigned. External yt-dlp, FFmpeg/ffprobe and Deno are not bundled.
- winget is required only for automatic maintenance. Catalogs may lag upstream; update discovery failures leave status unknown. Working manually installed tools remain usable. Cancelling maintenance may leave installed packages or independently elevated installers running; recheck tools and restart after PATH changes.
- Language evidence is extractor metadata, not speech recognition. Incorrect upstream labels cannot be reliably detected. Caption availability and automatic-caption quality depend on YouTube. Playback behavior and codec compatibility vary by player. Structural checks are not complete decoding tests.
- Active live streams, combined-only media and audio-only output are outside current capabilities. Fast fragments are approximate; playlists are whole-video only.
- Resume requires compatible work and destination. Changed source titles or TXT names can change subfolders; use the previous folder with automatic subfolders disabled when appropriate. Older partial layouts are not automatically migrated. Expired media URLs require retry with fresh metadata.
- Archive entries do not distinguish quality, container or track variants, and do not certify existing files. Separate destinations are needed for variants. Concurrent instances writing to one destination are not a supported coordinated workflow. Disk space/permissions may prevent report persistence.
- No separate opt-out for startup update discovery. See [privacy](PRIVACY.md). Use only supported YouTube sources and content you have permission to download.

## Development direction
The documentary baseline precedes the first functional Change. Pending work and debt are tracked in [GitHub Issues](https://github.com/ipeidro-source/youtube-smart-downloader/issues); this document is not a backlog. General-purpose post-download transformations remain outside product scope.

## Validation
The proposed infrastructure CI update classifies changes conservatively, validates OpenSpec with the approved standalone 1.15.0 distribution and retains full quality, media integration and Windows distribution checks for functional/unknown files, distributed notices and manual/reusable/release runs. The stable `CI result` gate checks required results and intentional skips. See [CI policy and branch-protection transition](architecture.md#ci-validation); remote protection remains unchanged and its migration requires separate authorization.

During preparation, the verified CLI validated platform-minimal v1 and all ten Specifications successfully; no active Changes exist. CI policy regression tests, local Ruff and mypy passed. Windows GUI, executable/startup and packaging evidence must come from the new Windows runner jobs before acceptance. The application behavior and Specifications are unchanged; no functional Change, release or AI inference is part of this work.
