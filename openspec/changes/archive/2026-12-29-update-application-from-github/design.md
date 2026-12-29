## Verified

- The published releases since v0.3.0 are immutable, and each one has `YouTubeSmartDownloader.exe` (about 20 MB) and `SHA256SUMS.txt`. The GitHub API returns the field `immutable`.
- `ReleaseClient` and `ReleaseCatalog` already have allowed origins, limits of size and time, cancellation, SHA-256 and a cache of six hours. `published_sha256` reads the format of `SHA256SUMS.txt`.
- `--smoke-test` opens the real interface without showing it and writes a result. It exists in the published versions, but its result does not include the version.
- In PyInstaller 6.22.3, the executable is opened again each time a module is imported for the first time. Its [source](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/PyInstaller/loader/pyimod01_archive.py) says that a running executable can be renamed, but that it cannot import from its archive afterwards.
- A program that starts another copy of itself needs `PYINSTALLER_RESET_ENVIRONMENT=1` ([documentation](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/doc/common-issues-and-pitfalls.rst)).
- Windows allows renaming a running executable, but not deleting it ([self-replace](https://docs.rs/self-replace/1.5.0/src/self_replace/lib.rs.html)). It has not been tested here: the test in the CI, with packaged executables that replace themselves, covers it before the manual one.
- In a one-file executable, the process that starts is the PyInstaller bootloader and the application is its child. Ending only the first one leaves the application running, so the whole process tree has to be stopped, as `ProcessRunner` already does.
- The bootloader compares the path of the executable, so step 7 below needs `PYINSTALLER_RESET_ENVIRONMENT=1`.

## Signature

Prices and conditions read on 2026-12-29.

| Option | Cost | For | Against |
|---|---|---|---|
| **Unsigned (chosen by the owner)** | None | Nothing blocks this Change | No protection from a compromised GitHub account. Each version starts without reputation in SmartScreen, and Smart App Control can block it |
| [SignPath Foundation](https://signpath.org/terms) | Free | Reputation can pass from one version to the next | Needs an application that can be rejected, a published signing policy and a manual approval of each release. The publisher shown is SignPath Foundation |
| [Certum Open Source](https://shop.certum.eu/code-signing.html) | 49 EUR | The same reputation | [The certificate shows the name of the person](https://certum.store/open-source-code-signing-on-simplysign.html), which section 10 of `AGENTS.md` forbids to publish. Signing needs a code from a phone |
| [Microsoft Artifact Signing](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) | About 10 USD a month | The easiest one to automate | Individuals only in the United States and Canada |
| [OV or EV certificate](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) | 150 to 300 USD, or more than 400 USD, a year | Available to anybody | The cost. EV [no longer avoids SmartScreen](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) |

No option removes the warnings from the first day.

A key of our own, outside GitHub, would protect from a compromised account, but it needs a step on a computer of the owner in every release and a library to verify it. It is discarded.

**What the verification proves.** HTTPS, the allowed origins and the SHA-256 detect a damaged or different file. An immutable release cannot be changed after it is published. Nothing here protects from somebody who can publish a release in this repository; the user still has to confirm it.

**Windows protections.** The application does not try to avoid them. If SmartScreen, Smart App Control or an antivirus prevents the downloaded file from running, the test of the new version fails before anything is replaced, and the message says that Windows or the antivirus may be blocking it.

## Decisions

### Discovery

- The application is one more `Distribution` for `ReleaseClient` and `ReleaseCatalog`, with the repository of this project, the tag `v` plus the version, `YouTubeSmartDownloader.exe` and `SHA256SUMS.txt`. It is not part of `SPECS`, so the tool management does not change.
- A release is eligible if it is not a draft or a pre-release, `immutable` is true, its tag is `vX.Y.Z` with only numbers and it has both files. The highest version is offered, only if it is higher than `__version__`.
- It runs in its own thread, which starts together with the tool check, once per session. Neither one waits for the other, and a tool operation neither waits for it nor cancels it. Closing the application cancels it and waits for it, like the other threads.
- The result is cached for six hours in its own file, `application-release.json`, next to `tool-releases.json`, because two threads must not rewrite the same file. "Check for updates" ignores the cache and renews it.
- It only exists in the Windows executable (`sys.frozen`). From the source code there is no check, and the button of About is not shown.
- **No waiting period.** For the tools it gives time to withdraw a bad release of somebody else. Here the owner tests and publishes, and a wait would delay the corrections of the application itself.

### Notice

It is a window like the update notice of the tools. "Update now" is the confirmation: there is no second question. It waits while there is another dialog, a download or a tool operation, and it does not need the tools to be ready, because the new version may be what corrects them.

The order is:

- **Missing or damaged tools:** their dialogs open as today, without waiting. The notice of the application is shown when they are closed.
- **Updates of the tools and the offer of managed copies:** they wait until the check of the application finishes or fails, for 20 seconds at most. If it finds a version, its notice goes first. If the wait ends before, they are shown, and the notice of the application comes after them.

### Replacement

The current process does it, in this order. `<name>` is the name of the running executable without `.exe`. The user can cancel until step 5 begins.

1. Check that there is no other instance (see "Other instances").
2. Create the file of the download in the folder of the executable, as `<name>.ytsd-update-<random>.exe`. This proves the write permission and the same volume.
3. Download it and compare its SHA-256.
4. Run it with `--smoke-test`. The result has to be correct and include the expected version. The limit is 60 seconds, the one of the first run of a tool. Then cancel the background checks and wait for them to end, because they could import modules during the replacement. The user can still cancel this wait.
5. Close the gate of the instances and check them again. Save the preferences and import every module that the next steps need. From here, the window does not accept other actions, and a request to close it is ignored: the process always finishes step 8 or 9.
6. Delete an earlier `<name>.ytsd-previous.exe`, if there is one. Rename the current executable to that name, and the new one to the original name.
7. Start the new version with `--after-update <file>` and `PYINSTALLER_RESET_ENVIRONMENT=1`, outside `ProcessRunner`, which would stop it when the current process ends.
8. The new version writes that file when its window is open and processing events. The current process then ends, without saving the preferences again.
9. If the new version cannot be started, ends before or does not confirm its version within 60 seconds, restore the previous one.

**Failures of steps 5 and 6.** The gate is opened, the download is deleted, the reason is explained and the window can be used again. If the preferences cannot be saved, there is only a warning, as today. No executable is left changed: if the earlier file cannot be deleted or the first renaming fails, the current executable still has its name; if the second one fails, the first one is undone.

**Cancelled checks.** If the update is cancelled or fails after the background checks were cancelled, and the window continues to be used, the tool check runs again.

**Restoration (step 9)**, in this order:

1. Stop the whole process tree of the new version, if it is running. If its end cannot be confirmed, continue, because Windows allows renaming a running executable.
2. Rename the new executable to `<name>.ytsd-update-<random>.exe`. It is not deleted first, because it could be in use.
3. Rename the previous one to the original name.
4. Delete the new one. If it is in use, the next start deletes it.
5. Open the gate, explain the failure and let the window be used again.

If step 2 or 3 of the restoration fails, the previous version is not deleted, and the message gives the names of the two files and says how to rename them. The gate is opened, and the window only lets the user read the message and close it: downloads and tool operations are not available, because it can no longer import from its file.

**Retries.** An antivirus can hold a file that has just been written or run. Each renaming or deletion of this section is tried again for up to 5 seconds before it counts as failed.

**Cleaning.** The application deletes `<name>.ytsd-previous.exe` and `<name>.ytsd-update-<random>.exe` only when its window is open and processing events, in every start, and after confirming if it was started with `--after-update`. It tries for up to 10 seconds, without blocking the window, because the earlier process may be ending. It first makes the check of step 1, and does not clean if there is another instance or it cannot be determined, because that one could be downloading an update; the next start tries again. After `--after-update`, it waits for the gate within those 10 seconds. `--smoke-test` never cleans. Only those exact patterns, with the name of the running executable, are deleted.

**Interruptions.** If the computer turns off or the Windows session ends:

| Moment | What remains | Next start |
|---|---|---|
| Before step 6 | The current version and an incomplete download | The download is deleted |
| Between the two renamings | No file with the original name; the previous version and the new one next to it | The user renames the previous one |
| Between steps 6 and 8 | The new version, not confirmed, with the original name, and the previous one | If the window of the new one opens, the previous one is deleted. If not, the previous one is still there and works |

`docs/UNINSTALL.md` and `docs/usage.md` explain how to recover the previous version in the last two cases.

| Alternative | Why not |
|---|---|
| A separate updater program | One more unsigned executable that replaces files, which is more suspicious for an antivirus |
| A script that waits and replaces | The same, and it cannot restore the previous version if the new one fails |
| Replacing at the next start | The user does not see the result, and a failure appears when they want to use it |
| Asking for elevation | Changes the trust in an unsigned file, and the application never needs it |

### Other instances

Another window of the same executable would fail after the replacement, because it could not import from its file. One that starts in the middle could also prevent the restoration.

`%LOCALAPPDATA%\YouTubeSmartDownloader\instances.lock` has 65 bytes, locked with `msvcrt.locking`: byte 0 is the gate and the other 64 are for the instances. Windows releases them if a process ends in any way.

- **Normal start:** before opening the window, lock the gate, take a free byte, keep it until the process ends, and release the gate. If the gate is closed for more than 5 seconds, say that the application is being updated and end.
- **Update:** step 1 closes the gate, tries to lock the bytes of the others and releases everything. Step 5 does the same, but keeps the gate closed until the process ends, in step 8, or until the restoration finishes. If any byte is taken, nothing is replaced.
- **`--after-update`:** it does not use the gate, which the earlier process keeps closed. It takes its own byte.
- **`--smoke-test`:** it uses neither.
- **No free byte:** the application says that too many windows are open and ends.
- **The file cannot be opened or locked for another reason:** the application starts and works, but it does not update itself or clean. "Update now" says that it could not check whether other windows are open, with a link to the release, and does not ask to close them. Other instances cannot see it, a limit that is accepted because they would have the same problem with the same file.

The lock includes every copy of the application of the same Windows user, also in other folders. It is stricter than necessary, and simpler to explain. It does not detect the same executable opened by another Windows user from a shared folder; `docs/usage.md` says it.

### Contract between versions

An installed version starts a newer one, so this cannot be corrected later in the versions already installed. Every future version keeps it.

| | `--smoke-test <file>` | `--after-update <file>` |
|---|---|---|
| What it does | Opens the interface hidden, checks it and ends | Opens the application normally |
| When it writes | Before ending, if everything is correct | When the window is open and processing events |
| Content | JSON in UTF-8: `status` is `ok` and `version` is `X.Y.Z` | The same |
| Not valid | No file, not JSON, another status or another version | The same; it is read until the limit of 60 seconds |

- The earlier version creates a private folder with `tempfile` in the temporary folder of the user and gives an absolute path in it, `smoke-test.json` or `started.json`. The file does not exist before.
- It is written completely or not at all, with `atomic_text`. Unknown fields are ignored.
- The earlier version deletes the folder at the end, whatever the result. The new one never deletes it.
- If the new version cannot write the file, it continues to work; the earlier one stops it at the limit.

### Previous version

It is kept only until the new one confirms. That covers the failure that the user cannot solve, a version that does not start. Keeping it longer would need another button, about 20 MB, and a preferences format that older versions can read. Any earlier version is still on GitHub.

### Values

All of them are internal: technical timeouts and limits, not settings. Six hours of cache and the 60 seconds of the first run already have a constant and are reused. These get a named constant in `app_update.py`: the confirmation of the new version (60 seconds), each renaming or deletion (5 seconds), the cleaning (10 seconds), the wait for the gate (5 seconds) and the 64 instances. The wait of the notices of the tools (20 seconds) gets it in `app.py`. The limit of the download is the one of the tools.

### Tests on Windows

- **In the CI**, `scripts/check_update_windows.py` builds small one-file executables with PyInstaller. They use the real `app_update` module, and each one includes its version and its behavior. The first one replaces itself from a local server with: a correct one; one that ends without confirming; one that stays open without confirming; and a file that is not an executable, given after the test of step 4 to force the failure of step 7. After each failure, the first one has to continue working under its original name. They are not uploaded.
- The same script replaces one of them with the packaged application, to check the contract. It uses temporary `APPDATA` and `LOCALAPPDATA` folders, with the check at startup turned off, and stops the process tree as soon as it confirms.
- **For the manual test**, `scripts/build_windows.py --update-origin <url>` includes a file with the address of a local server in the executable. It is the only way to change the origin: there is no option, environment variable or setting. The published build does not use it, and `scripts/check_windows_exe.py`, which the CI runs on the published executable, fails if that file is present. The versions of the test executables are changed in a temporary copy that is never committed.

## Relation with other work

- **Pull Requests 97, 98, 99 and 102, for version 0.4.2:** `choose-audio-quality` modifies the requirements "Advanced settings" and "Local preferences" of `desktop-interface`. This Change only adds requirements with new names, so no requirement is in both and they can be archived in any order. The implementation starts after those Pull Requests, because they change the same window and `settings.py`.
- **A release started with "Run workflow":** it does not affect this Change if it still publishes a `vX.Y.Z` tag, the same file names and an immutable release with all its files from the first moment. A test of the workflow checks the names that the application expects.
