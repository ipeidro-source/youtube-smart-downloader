## MODIFIED Requirements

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
