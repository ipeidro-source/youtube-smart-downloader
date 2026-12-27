## MODIFIED Requirements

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
