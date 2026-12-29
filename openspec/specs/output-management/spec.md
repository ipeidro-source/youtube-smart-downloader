# output-management

## Purpose

Manage destination naming, non-overwriting publication, download archives and local session reports.

## Requirements

### Requirement: Destination
The system SHALL support a user-selected destination and optional source-named subfolder for videos, playlists and TXT queues, using Windows-safe names.

#### Scenario: TXT subfolder
- **WHEN** subfolders are enabled for a TXT import
- **THEN** entries share a folder named after the TXT source.

#### Scenario: No subfolder
- **WHEN** subfolders are disabled
- **THEN** outputs go directly into the selected destination.

#### Scenario: Output filename
- **WHEN** a video is published
- **THEN** its filename includes a sanitized source title, video identifier and selected extension, with an ordered numeric prefix for playlist or TXT entries and a normalized range for fragments.

#### Scenario: Name of the subfolder
- **WHEN** subfolders are enabled
- **THEN** it is named after the video title, the playlist title or the TXT file.

#### Scenario: Unsafe name
- **WHEN** a title contains characters that Windows does not allow, ends in a dot or space, or is a reserved device name
- **THEN** the name is adapted to a valid one.

#### Scenario: Position in the queue
- **WHEN** a playlist or TXT entry is published
- **THEN** its name starts with its position with at least three digits, such as `001 - `.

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

### Requirement: Session reports
The system SHALL retain local session reports and a latest-report copy, distinguishing downloaded, archived, omitted, failed and cancelled outcomes and recording selected/missing tracks and diagnostic metadata where available.

#### Scenario: Interrupted session
- **WHEN** a session is cancelled after completed entries
- **THEN** the report preserves completed outcomes and cancellation state.

#### Scenario: Report persistence failure
- **WHEN** a report cannot be written
- **THEN** the error is surfaced rather than claiming successful persistence.

#### Scenario: Latest report with subfolder
- **WHEN** a subfolder is used
- **THEN** the latest report is available in the destination and in the subfolder.

#### Scenario: After each video
- **WHEN** a video of the queue finishes, fails or is omitted
- **THEN** the report on disk already includes it.

#### Scenario: Fragment
- **WHEN** a fragment is requested
- **THEN** the report includes its start and end.

#### Scenario: Subtitle not downloaded
- **WHEN** a video is published without a selected subtitle
- **THEN** its result includes the language and the reason, separately from the subtitles that the video does not offer.

#### Scenario: Stopped queue
- **WHEN** a queue stops because of a persistent block by YouTube and there are entries left
- **THEN** the report lists the entries not processed and its final state says that the session was stopped.
