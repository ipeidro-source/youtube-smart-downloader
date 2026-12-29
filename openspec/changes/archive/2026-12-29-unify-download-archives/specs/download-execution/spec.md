## MODIFIED Requirements

### Requirement: Block by YouTube
The system SHALL try a request that YouTube blocks once more after the configured wait and, if it is blocked again, stop requesting videos and explain it without recommending unsupported actions.

#### Scenario: Bot check
- **WHEN** YouTube asks to confirm that the user is not a bot
- **THEN** the status shows the wait, and the same video is requested once more when it ends.

#### Scenario: Temporary block
- **WHEN** the request after the wait succeeds
- **THEN** the video is processed and the queue continues normally.

#### Scenario: Persistent block
- **WHEN** the request after the wait is also blocked
- **THEN** no more requests are made, and the error says that YouTube is rejecting requests for now and recommends trying again later, without mentioning cookies.

#### Scenario: Too many requests
- **WHEN** inspecting a video or a playlist fails because of a limited session or HTTP 429
- **THEN** it is handled like the bot check.

#### Scenario: Limit while downloading
- **WHEN** downloading the video or audio is answered with HTTP 429
- **THEN** it is handled like the bot check, and the second attempt uses the metadata already inspected and keeps the partial download.

#### Scenario: Blocked individual video
- **WHEN** an individual video is still blocked after its retry
- **THEN** it is reported as failed and the session completes with errors.

#### Scenario: Blocked playlist
- **WHEN** reading a playlist is still blocked after its retry
- **THEN** the session is reported as failed with the same explanation, without entries.

#### Scenario: Remaining entries
- **WHEN** an entry of a queue is still blocked after its retry
- **THEN** that entry is reported as failed, and the following ones are not requested and are reported as not processed.

#### Scenario: Repeated list
- **WHEN** the user repeats a stopped list of videos later with the same folder and options
- **THEN** the videos already downloaded are skipped and the others are processed. With only the audio or the subtitles, `audio-files` and `subtitle-files` describe the repetition.
