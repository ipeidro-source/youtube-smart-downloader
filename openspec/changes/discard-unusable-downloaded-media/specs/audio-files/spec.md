## MODIFIED Requirements

### Requirement: Audio failures and recovery
The system SHALL save the languages that it can get when others fail, and SHALL apply to the audio the cancellation, recovery, complete media and block rules of a video download.

#### Scenario: One language fails
- **WHEN** the audio of one language cannot be downloaded or validated, for a reason other than a block by YouTube
- **THEN** the others are saved, and the log and the report say which one failed and why.

#### Scenario: Limit of YouTube
- **WHEN** YouTube rejects the audio because of too many requests
- **THEN** it is requested once more after the configured wait. If it is rejected again, the video is reported as failed, its files already saved are kept and archived, and the list stops.

#### Scenario: Missing part
- **WHEN** a part of the audio could not be acquired completely
- **THEN** that language fails and no file with a gap is published.

#### Scenario: Retry
- **WHEN** the user repeats an interrupted download of a whole audio with the same folder and options
- **THEN** the finished languages are not requested again, and the partial one continues where possible.

#### Scenario: Partial work of another choice
- **WHEN** partial work of the video exists in the folder
- **THEN** it is not mixed with the one of the audio.

#### Scenario: Cancellation
- **WHEN** the user cancels after some files were saved
- **THEN** those files are kept and archived.

#### Scenario: Rejected file
- **WHEN** the audio of a language was acquired, but its finished file fails the validation
- **THEN** that language fails, and a compatible retry acquires its audio again. The languages already saved do not change.
