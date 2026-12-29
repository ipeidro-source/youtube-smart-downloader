## MODIFIED Requirements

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
