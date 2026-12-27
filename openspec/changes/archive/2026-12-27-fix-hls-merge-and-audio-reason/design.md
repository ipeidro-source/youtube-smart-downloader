## Verified

With yt-dlp 2026.12.12 and FFmpeg 6.1 on Linux, using local synthetic media:

- An HLS video with some MPEG-TS packets without timestamps fails to merge into Matroska with "Conversion failed!", also when the audio is a direct format. The same HLS video with its timestamps merges correctly.
- yt-dlp reports only the last line of the FFmpeg output. The useful lines appear only with `--verbose`.

From the yt-dlp source code, not tested with YouTube: its HLS audio formats have no codec, so the application does not select them. The audio order does not need this change.

**Accepted on Windows**, with the executable built by CI: a video affected by #53 was downloaded and merged, and a video with only generic Spanish audio was skipped for Spanish (Spain) with the new reason. The log in #53 names stream 1, the audio track in the merge of the application, while the synthetic test fails in stream 0, the video. That difference was not explained, because the original formats are not known.

## Decisions

### HLS goes after the other formats, only at the same height and frame rate

The order becomes height, frame rate, not HLS, and total bitrate. Resolution and frame rate remain more important than avoiding HLS, so the change never lowers either of them.

**Trade-off:** the higher bitrate of HLS is not always an artifact of its metadata. yt-dlp labels an HLS format as "Premium" (itag 616), and it can be better than the direct format of the same resolution. The application will no longer choose it if there is a direct one. A download that finishes is preferred to a possible gain in quality.

Alternative rejected: excluding HLS completely. It would lower the resolution, or skip the video, when only HLS reaches the requested quality.

### The FFmpeg reason comes from the verbose output of yt-dlp

The download runs with `--verbose`. Its output includes command lines, private paths and signed URLs, so it is not shown or stored: only the recognized FFmpeg error lines are added to the error, after removing paths and URLs. yt-dlp also passes `-loglevel repeat+level+info` to the FFmpeg merge, so that each line has its level and the errors are recognized by it and not by their text.

Alternatives rejected:

- Lowering the FFmpeg log level through yt-dlp. Tested: the last line becomes "Error muxing a packet", which does not explain the cause either.
- Repeating the merge with FFmpeg after a failure. It duplicates the logic of yt-dlp and takes longer.

### HLS timestamps are not repaired

Tested with the synthetic video: `-fflags +genpts` still fails. The `setts=ts=TS-STARTPTS` filter, suggested in the yt-dlp issue, completes the merge, but decoding the result reports errors. It would need real samples to prove that audio and video stay synchronized. If HLS-only failures appear in practice, they need their own Issue.
