## ADDED Requirements

### Requirement: Outdated extractor diagnosis
The system SHALL explain acquisition failures caused by yt-dlp being unable to solve the current YouTube player challenge, instead of presenting only the generic extractor error.

#### Scenario: Failed run after challenge failure
- **WHEN** a yt-dlp run reports a failed YouTube player challenge and then fails
- **THEN** the reported error first states that the installed yt-dlp is likely outdated for the current YouTube player, recommends updating tools and retrying, and keeps the original yt-dlp error.

#### Scenario: Unrelated failure
- **WHEN** a yt-dlp run fails without reporting a failed player challenge
- **THEN** the original error is reported unchanged.

#### Scenario: Recovered run
- **WHEN** a yt-dlp run reports a failed player challenge but completes successfully
- **THEN** processing continues without an error.
