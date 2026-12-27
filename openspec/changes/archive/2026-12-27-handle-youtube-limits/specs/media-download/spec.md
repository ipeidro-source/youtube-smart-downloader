## MODIFIED Requirements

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
