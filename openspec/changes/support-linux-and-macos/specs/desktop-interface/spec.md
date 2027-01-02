## ADDED Requirements

### Requirement: Folders of each system
The system SHALL keep its preferences, caches and managed tools in the folders that each operating system reserves for each user, and propose the downloads folder of the user as the default destination.

#### Scenario: Windows
- **WHEN** the application runs on Windows
- **THEN** every folder is the one of version 0.5.0, and the existing preferences and tools are used.

#### Scenario: Linux
- **WHEN** the application runs on Linux
- **THEN** it uses the configuration, cache and data folders of the XDG specification, or their defaults if they are not defined or not absolute.

#### Scenario: macOS
- **WHEN** the application runs on macOS
- **THEN** it uses `Library/Application Support` and `Library/Caches` of the user.

#### Scenario: Downloads folder in another language
- **WHEN** there is no saved destination and the Linux desktop has a downloads folder configured, such as `~/Descargas`
- **THEN** that one is proposed.

#### Scenario: Downloads folder not configured
- **WHEN** the configuration of the Linux desktop is missing, is not valid or gives the home folder itself
- **THEN** `Downloads` in the home folder is proposed.

#### Scenario: Earlier preferences outside Windows
- **WHEN** there are no preferences in the folder of the system and an earlier version left them in `~/.config`
- **THEN** they are used and saved in the folder of the system, and the earlier file is not deleted.

### Requirement: Texts of each system
The system SHALL show only texts that apply to the operating system in use.

#### Scenario: Outside Windows
- **WHEN** the application runs on Linux or macOS
- **THEN** no window, message or log line of the application names the Windows system or winget, and no option of winget is shown.

#### Scenario: On Windows
- **WHEN** the application runs on Windows
- **THEN** the origin and the alternatives of a copy installed by winget are shown as before.

### Requirement: Controls of each system
The system SHALL offer the same controls on Windows, Linux and macOS.

#### Scenario: Language list
- **WHEN** the user opens the language list, searches, moves with the wheel or the keyboard, chooses a language or clicks outside
- **THEN** the list works in the same way on the three systems, and the click outside does not press another control.

#### Scenario: Scrolling
- **WHEN** the user moves the wheel or the touchpad over a list
- **THEN** it moves in the direction that the system indicates.

#### Scenario: Dialogs and icon
- **WHEN** a window or dialog opens
- **THEN** it appears over the main one, and the windows have the icon of the application where the system shows it.

#### Scenario: Quit on macOS
- **WHEN** the user chooses Quit in the macOS menu or presses Command+Q
- **THEN** the same happens as when closing the window, including the question if work is active.

#### Scenario: Link without a browser
- **WHEN** the user opens a link and the system cannot open a browser
- **THEN** the address is shown so that the user can copy it.
