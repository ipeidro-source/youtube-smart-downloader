# media-download

## Purpose

Acquire selected independent video and audio streams from YouTube with an explicit video quality preference.

## Requirements

### Requirement: Independent media
The system SHALL acquire the selected independent video and audio streams using inspected source metadata; active live streams and combined-only formats are not supported.

#### Scenario: Combined only
- **WHEN** no eligible independent video/audio combination is available
- **THEN** no combined-only output is silently substituted.

#### Scenario: Live stream
- **WHEN** the source is actively live
- **THEN** the video is not downloaded.

#### Scenario: Selected streams
- **WHEN** eligible media are selected
- **THEN** acquisition uses those inspected tracks without implicit format fallback.

#### Scenario: Same metadata
- **WHEN** a video has been inspected and its tracks selected
- **THEN** the media is acquired from that same metadata.

#### Scenario: Personal configuration
- **WHEN** the user has a yt-dlp configuration file
- **THEN** it is ignored.

#### Scenario: Sign-in required
- **WHEN** YouTube requires an account to access the video
- **THEN** the video fails, because the application does not sign in or import cookies.

#### Scenario: Failed acquisition
- **WHEN** acquiring the media or a subtitle fails
- **THEN** the original error is reported and the video is not inspected again until the user retries.

### Requirement: Video quality
The system SHALL offer best available, 1080p, 720p and 480p video quality preferences and respect a selected maximum resolution.

#### Scenario: Resolution cap
- **WHEN** 720p is selected and higher-resolution streams exist
- **THEN** an eligible stream above 720p is not selected.

#### Scenario: Unknown height
- **WHEN** a format has unknown height and a resolution cap is selected
- **THEN** it cannot bypass the cap.

#### Scenario: Ranking eligible video formats
- **WHEN** multiple independent video formats are eligible under the selected quality preference
- **THEN** selection favors the highest reported height, then frame rate, then formats that are not HLS, then total bitrate.

#### Scenario: HLS with a higher bitrate
- **WHEN** an HLS format and a direct format have the same height and frame rate, and HLS reports a higher bitrate
- **THEN** the direct format is selected.

#### Scenario: HLS with a higher resolution or frame rate
- **WHEN** only an HLS format reaches the highest eligible height, or the highest frame rate at that height
- **THEN** the HLS format is selected.

#### Scenario: No eligible video
- **WHEN** no independent video format satisfies the selected quality
- **THEN** the entry is omitted rather than silently selecting a format outside the policy.

### Requirement: Complete media
The system SHALL NOT publish a video when yt-dlp or FFmpeg reports that a part of its selected video or audio could not be acquired completely.

#### Scenario: Missing part of a whole video
- **WHEN** the video or audio is acquired in parts and one of them is still unavailable after the attempts of the downloader
- **THEN** the video fails with a reason that says that a part of the media could not be downloaded, and it is neither published nor archived.

#### Scenario: Missing part of a range
- **WHEN** a temporal range is requested and a part of the video or audio needed to produce it is reported by FFmpeg as skipped or as ended before its full size
- **THEN** the range fails in the same way, even if the duration of the result is the expected one.

#### Scenario: Private data in the reason
- **WHEN** a missing part is reported
- **THEN** the reason does not include media URLs or private paths.

#### Scenario: Retry of a whole video
- **WHEN** the user retries a whole video that failed because of a missing part, with compatible work, and the part is available
- **THEN** the video is published complete, and the parts already acquired are not requested again, except the ones of a track that FFmpeg downloads.

#### Scenario: Unconfirmed track of a whole video
- **WHEN** the download of a whole video, or of only its audio, ends without success because of a missing part, a limit of YouTube, a cancellation or another failure, and a track was finished in that attempt, but the application had not yet read that the downloader continued with the next step
- **THEN** the file of that track, and any file assembled in that attempt, are not reused by any later attempt, in the same session or in another one.

#### Scenario: Confirmed and partial tracks of a whole video
- **WHEN** the download ends in the same way, and there are tracks finished before that attempt, tracks after which the application read that the downloader continued with the next step, or tracks that yt-dlp itself was downloading and did not finish
- **THEN** a compatible retry reuses them.

#### Scenario: Retry of a range
- **WHEN** the user retries a range that failed because of a missing part, and the part is available
- **THEN** the range is acquired again, without reusing the media of the failed attempt, and published complete.
