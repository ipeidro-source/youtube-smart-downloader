# application-update Specification

## Purpose
Find newer versions of the application in the GitHub releases of the project and, on Windows and Linux and after the confirmation of the user, download, verify and install them, with recovery of the previous version if the new one does not start. On macOS, they are only announced.

## Requirements

### Requirement: Application version discovery
The system SHALL look for a newer version of the application in the GitHub releases of the project at startup, in the background and once per session, and reuse a successful result for six hours. Only stable and immutable releases with a version number, the file for the system in use and its checksums are eligible, without a waiting period. That file is the executable on Windows, the x64 package on Linux and the arm64 preview package on macOS.

#### Scenario: Newer version
- **WHEN** an eligible release has a higher version than the running one
- **THEN** the highest one is announced and nothing is downloaded.

#### Scenario: Nothing newer
- **WHEN** the highest eligible release is the running version or an older one
- **THEN** no notice is shown.

#### Scenario: Release not eligible
- **WHEN** a newer release is a draft, a pre-release or not immutable, or lacks the file for the system in use or its checksums
- **THEN** it is not offered.

#### Scenario: Check fails
- **WHEN** GitHub is unreachable, limits requests or returns unrecognized data
- **THEN** the log says that the state is unknown, no dialog is shown and the application can be used.

#### Scenario: Tools not ready
- **WHEN** a required tool is missing or does not work
- **THEN** newer versions of the application are still looked for and announced.

#### Scenario: Startup check turned off
- **WHEN** the user has turned off "Look for new versions at startup"
- **THEN** GitHub is not asked for versions of the application at startup, and the discovery of tool updates does not change.

#### Scenario: Run from the source code
- **WHEN** the application does not run from one of its published packages
- **THEN** it does not look for newer versions or offer to do it.

### Requirement: Application update notice
The system SHALL announce a newer version in a modal notice with the installed and available versions, the approximate download size, a link to the release page, "Later" and, on Windows and Linux, "Update now".

#### Scenario: When it is shown
- **WHEN** the startup check finds a newer version
- **THEN** the notice is shown once in that session, when no download, tool operation or other dialog is active.

#### Scenario: Order with the notices of the tools
- **WHEN** there are also updates of the tools or an offer to switch to managed copies
- **THEN** they wait for the result of the check of the application, for 20 seconds at most, and are shown after its notice if there is a newer version.

#### Scenario: Missing or damaged tools
- **WHEN** a dialog about missing or damaged tools is needed
- **THEN** it is shown without waiting for the check of the application, whose notice is shown afterwards.

#### Scenario: Later
- **WHEN** the user chooses "Later" or closes the notice
- **THEN** nothing is downloaded or changed, and the startup check can announce it again at the next start.

#### Scenario: What is new
- **WHEN** the user opens the link
- **THEN** the release page opens in the browser and the notice stays open.

#### Scenario: Notice on macOS
- **WHEN** a newer version is announced on macOS
- **THEN** the notice offers "Open download page" instead of "Update now", and says that the application has to be replaced by hand.

### Requirement: Manual version check
The system SHALL let the user check for a newer version from the About window, without using the stored result.

#### Scenario: Newer version found
- **WHEN** the user selects "Check for updates" and a newer version exists
- **THEN** the same notice is shown, also if it was already shown in the session.

#### Scenario: Up to date
- **WHEN** there is no newer version
- **THEN** the window says that the application is up to date.

#### Scenario: Check fails
- **WHEN** GitHub cannot be asked
- **THEN** the window says that it could not check and the reason, not that the application is up to date.

#### Scenario: Work in progress
- **WHEN** a download or a tool operation is running
- **THEN** the button is unavailable.

### Requirement: Verified application update
On Windows and Linux, the system SHALL replace its executable only after the user chooses "Update now", the SHA-256 of the downloaded file matches the one published in the same release, and the new executable starts correctly and reports the announced version. It SHALL NOT request elevation.

#### Scenario: Correct update
- **WHEN** the download is verified and starts correctly
- **THEN** the new version replaces the executable, with the same name and folder, and opens with the same preferences, and the earlier one closes.

#### Scenario: Progress and cancellation
- **WHEN** the new version is being downloaded or tested
- **THEN** the progress is visible, no download can start, and the user can cancel it without any change.

#### Scenario: Verification failure
- **WHEN** the checksum is missing or different, or the download is interrupted or larger than allowed
- **THEN** the file is deleted without being run, the reason is shown and the current version continues.

#### Scenario: New version does not work
- **WHEN** the downloaded file does not start, does not finish its test within 60 seconds or reports another version
- **THEN** it is deleted, nothing is replaced, and the message says that the system may be blocking it or, on Windows, that Windows or the antivirus may be doing it.

#### Scenario: Folder without write permission
- **WHEN** the application cannot write in the folder of its executable
- **THEN** it explains it and offers to open the release page, without downloading anything.

#### Scenario: Not enough space
- **WHEN** the disk fills up during the download
- **THEN** the incomplete file is deleted, the reason is shown and the current version continues.

#### Scenario: Another instance
- **WHEN** the same user of the system has another instance of the application open
- **THEN** nothing is replaced and the user is asked to close the other windows and try again.

#### Scenario: Other instances unknown
- **WHEN** the application cannot determine whether another instance is open
- **THEN** nothing is replaced, and it explains it and offers to open the release page.

#### Scenario: Opened during the replacement
- **WHEN** the user opens the application while its executable is being replaced
- **THEN** it says that an update is in progress and ends, and the update is not affected.

#### Scenario: Closing during the replacement
- **WHEN** the user tries to close the window after the replacement has begun
- **THEN** the window stays until the new version confirms or the previous one is restored.

#### Scenario: Preferences
- **WHEN** the replacement is going to begin
- **THEN** the current preferences are saved, and the earlier process does not save them again after the new version opens.

#### Scenario: Package on Linux
- **WHEN** the package for Linux is verified
- **THEN** only its executable is extracted, next to the current one and with permission to run, and the documents of the earlier version do not change.

#### Scenario: Unexpected package on Linux
- **WHEN** the verified package does not have the expected executable as a normal file, or it is larger than allowed
- **THEN** the download is deleted without running anything, the reason is shown and the current version continues.

#### Scenario: Opened through a link
- **WHEN** the application was opened on Linux through a symbolic link
- **THEN** the real executable is replaced, and the link opens the new version.

#### Scenario: macOS
- **WHEN** the application runs on macOS
- **THEN** it never downloads or replaces itself.

### Requirement: Recovery of the previous version
The system SHALL keep the previous executable until the new version confirms that its window is open, and restore it under its original name if that does not happen.

#### Scenario: New version confirmed
- **WHEN** the new version confirms that it has started
- **THEN** the earlier process ends and the previous executable is deleted, at the latest when the application is opened again.

#### Scenario: New version not confirmed
- **WHEN** the new version cannot be opened, ends or does not confirm its version within 60 seconds after the replacement
- **THEN** it is stopped with all its processes, the previous executable gets its original name back, the failure is explained and the earlier window can still be used.

#### Scenario: Replacement fails
- **WHEN** the current executable cannot be renamed, or the new one cannot get its name, after trying for 5 seconds
- **THEN** the current executable keeps its original name, the download is deleted and the failure is explained.

#### Scenario: Restoration fails
- **WHEN** the previous executable cannot get its original name back
- **THEN** it is not deleted, the message names the files and explains how to rename them, and the window can only be closed.

#### Scenario: Leftovers
- **WHEN** the window of the application is open and files of an earlier update of the same executable remain in its folder, and no other instance is open
- **THEN** they are deleted if they are not in use, and no other file is deleted.

#### Scenario: Interrupted before the confirmation
- **WHEN** the computer turns off after the replacement and before the new version confirms
- **THEN** the previous executable remains in the folder until the window of the new version opens.
