## ADDED Requirements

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
