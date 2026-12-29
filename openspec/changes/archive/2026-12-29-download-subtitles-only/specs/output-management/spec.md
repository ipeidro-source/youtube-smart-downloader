## MODIFIED Requirements

### Requirement: Publication and archive
The system SHALL protect existing destination files from overwrite and, when the video is downloaded, record successful archive entries only after validation and publication.

#### Scenario: Existing file
- **WHEN** the intended output already exists
- **THEN** existing user media is not overwritten.

#### Scenario: Archived video
- **WHEN** a video is requested and its whole-video identity is already archived
- **THEN** it is not claimed as a new download.

#### Scenario: Distinct fragment
- **WHEN** a whole video is archived but a fragment is requested
- **THEN** the whole-video archive does not skip the fragment.

#### Scenario: Different variant
- **WHEN** an archived identity is requested with different track or quality preferences
- **THEN** archive eligibility still depends on video identity or normalized range, not variant.

#### Scenario: Archived file absent
- **WHEN** an identity is present in the applicable destination archive but its previously downloaded file is missing or changed
- **THEN** the archive still prevents a new download; it does not certify the existence or integrity of that file.

#### Scenario: Existing file and retry
- **WHEN** the intended output exists, the video fails for that reason and the user moves the file before retrying
- **THEN** the finished work is validated and published without downloading it again.

#### Scenario: Existing file and missing subtitle
- **WHEN** in that same case the finished work lacks a subtitle that could not be downloaded
- **THEN** only the missing subtitle is requested again, the video and audio are not, and if it is still missing the video is published with the same warning.

#### Scenario: Another folder
- **WHEN** an identity is archived in one folder and requested in another
- **THEN** it is downloaded, because each folder has its own archive.

#### Scenario: Failed or omitted video
- **WHEN** a video fails, is omitted or is cancelled
- **THEN** it is not added to the archive.

#### Scenario: Finished work
- **WHEN** a video is published
- **THEN** its partial work is deleted; if that is not possible, the video still counts as downloaded and a warning is shown.

#### Scenario: Archived entry of a queue
- **WHEN** videos are requested and an entry of a playlist or TXT queue is already archived in its folder
- **THEN** it is reported as archived without requesting the video.

#### Scenario: Missing subtitle
- **WHEN** a video is published without a subtitle that could not be downloaded
- **THEN** it is archived like any other video, and the warning recommends repeating the same source later with the same folder and "Subtitles only".

#### Scenario: Other content
- **WHEN** something other than the video is requested, such as only its subtitles
- **THEN** this archive neither prevents it nor changes.
