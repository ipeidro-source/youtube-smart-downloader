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
- **THEN** the entry of the whole video does not skip the fragment, nor the reverse, nor the one of another fragment.

#### Scenario: Different variant
- **WHEN** an archived video identity is requested with different track or quality preferences
- **THEN** archive eligibility still depends on video identity or normalized range, not variant.

#### Scenario: Archived file absent
- **WHEN** an identity is present in the archive of videos of the destination but its previously downloaded file is missing or changed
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
The system SHALL keep one report file for each session in a visible folder of the destination, never overwrite or delete the report of another session, and distinguish downloaded, archived, omitted, failed and cancelled outcomes and record selected/missing tracks and diagnostic metadata where available.

#### Scenario: Interrupted session
- **WHEN** a session is cancelled after completed entries
- **THEN** the report preserves completed outcomes and cancellation state.

#### Scenario: Report persistence failure
- **WHEN** a report cannot be written
- **THEN** the error is surfaced rather than claiming successful persistence.

#### Scenario: Several sessions
- **WHEN** three sessions end with the same destination, whatever each one downloads
- **THEN** `download-reports` has three reports, and the first two have not changed.

#### Scenario: Name
- **WHEN** a session starts
- **THEN** its report is `download-report YYYY-MM-DD hh-mm-ss.json`, with the local date and time of the start.

#### Scenario: Same name
- **WHEN** a report with that name already exists
- **THEN** it does not change, and the new one adds a number, such as ` (2)`.

#### Scenario: Latest report with subfolder
- **WHEN** a subfolder is used for the source
- **THEN** the report is in `download-reports` of the destination chosen by the user, and there is no copy in the subfolder.

#### Scenario: Reports of earlier versions
- **WHEN** the destination has `.ytsd-reports` or `download-report.json`
- **THEN** they are neither changed nor deleted, and the new reports are not saved there.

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

### Requirement: Archive files
The system SHALL keep in each folder one archive file for each kind of content, `.ytsd-video.txt`, `.ytsd-audio.txt` and `.ytsd-subtitles.txt`, each one with whole videos and fragments, and SHALL still recognize what earlier versions recorded.

#### Scenario: Kinds of content
- **WHEN** the video, the audio and the subtitles of the same source are requested to the same folder, in any order
- **THEN** none of them prevents the others.

#### Scenario: Whole video and fragment
- **WHEN** a whole video and one of its fragments are downloaded to the same folder
- **THEN** both are in `.ytsd-video.txt`, as different entries.

#### Scenario: Archives of earlier versions
- **WHEN** a folder has `.ytsd-archive.txt` or `.ytsd-clips.txt` and a video or fragment recorded there is requested
- **THEN** it is archived, as before.

#### Scenario: Joining
- **WHEN** a video or fragment is recorded in a folder that has those files
- **THEN** their entries and the new one are saved together in `.ytsd-video.txt`, and only then the old files are deleted.

#### Scenario: Interrupted joining
- **WHEN** the work stops after saving `.ytsd-video.txt` and before deleting the old files
- **THEN** no entry is lost, and the next recorded video finishes the joining.

#### Scenario: Old file that cannot be deleted
- **WHEN** an old file cannot be deleted
- **THEN** the video counts as downloaded, a warning names that file, and its entries are still recognized.

#### Scenario: Archive that cannot be written
- **WHEN** a video is published but the archive of videos cannot be written
- **THEN** the video counts as downloaded, a warning says that it was not recorded, and the archives that already exist do not change.

#### Scenario: Nothing recorded
- **WHEN** nothing new is recorded in a session
- **THEN** the old files do not change.

#### Scenario: Audio of earlier downloads
- **WHEN** a folder already has `.ytsd-audio.txt`
- **THEN** the file and its entries are still valid.

### Requirement: Length of the names
The system SHALL produce file and folder names that the operating system admits, whatever the script of the title, and SHALL shorten only the title.

#### Scenario: Long title outside Windows
- **WHEN** the complete name of a file or subfolder would have more than 255 bytes in UTF-8 on Linux or macOS
- **THEN** the title is shortened by whole characters until the name fits, and the position, identifier, range, language and extension are complete.

#### Scenario: Short title
- **WHEN** the complete name fits in the limits
- **THEN** it is the same on the three systems.

#### Scenario: Names on Windows
- **WHEN** a name is produced on Windows
- **THEN** it is the same as in version 0.5.0, so that files already downloaded are recognized.

#### Scenario: Characters of the names
- **WHEN** a name is produced on Linux or macOS
- **THEN** it is also adapted to the characters and reserved names of Windows, so that the file can be copied there.

### Requirement: Publication on disks without hard links
The system SHALL publish finished files without replacing an existing one also in destinations whose disk does not support hard links.

#### Scenario: Disk without hard links
- **WHEN** the destination is on a disk such as exFAT or FAT and the name is free
- **THEN** the complete file is published with its final name.

#### Scenario: Existing file
- **WHEN** a file with that name exists on such a disk, or another program creates it just before the publication
- **THEN** it does not change, and the failure is the same as on any other disk.

#### Scenario: Publication fails
- **WHEN** the file cannot be published
- **THEN** the reason is reported, the finished work is kept for the next attempt and no empty or incomplete file is left with the final name while the application is running.
