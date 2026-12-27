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
