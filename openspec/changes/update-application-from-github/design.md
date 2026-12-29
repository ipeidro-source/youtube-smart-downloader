## Verified

- The published releases since v0.3.0 are immutable, and each one has `YouTubeSmartDownloader.exe` (about 20 MB) and `SHA256SUMS.txt`. The GitHub API returns the field `immutable`.
- `ReleaseClient` and `ReleaseCatalog` already have allowed origins, limits of size and time, cancellation, SHA-256 and a cache of six hours. `published_sha256` reads the format of `SHA256SUMS.txt`.
- `--smoke-test` opens the real interface without showing it and writes a result. It exists in the published versions, but its result does not include the version.
- In PyInstaller 6.22.3, the executable is opened again each time a module is imported for the first time. Its [source](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/PyInstaller/loader/pyimod01_archive.py) says that a running executable can be renamed, but that it cannot import from its archive afterwards.
- A program that starts another copy of itself needs `PYINSTALLER_RESET_ENVIRONMENT=1` ([documentation](https://github.com/pyinstaller/pyinstaller/blob/v6.22.3/doc/common-issues-and-pitfalls.rst)).
- Windows allows renaming a running executable, but not deleting it ([self-replace](https://docs.rs/self-replace/1.5.0/src/self_replace/lib.rs.html)). It has not been tested here: the script for the CI and the manual test cover it.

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
- It runs in the thread of the tool check, after the tools and whatever their result, once per session. The result is cached for six hours in `tool-releases.json`. "Check for updates" ignores the cache and renews it.
- It only exists in the Windows executable (`sys.frozen`). From the source code there is no check, and the button of About is not shown.
- **No waiting period.** For the tools it gives time to withdraw a bad release of somebody else. Here the owner tests and publishes, and a wait would delay the corrections of the application itself.

### Notice

It is a window like the update notice of the tools. It does not need the tools to be ready, because the new version may be what corrects them. It waits while there is another dialog, a download or a tool operation. "Update now" is the confirmation: there is no second question.

### Replacement

The current process does it, in this order. It can be cancelled until step 5.

1. Check that there is no other instance.
2. Create the file of the download in the folder of the executable, as `<name>.ytsd-update-<random>.exe`. This also proves the write permission and the same volume.
3. Download it and compare its SHA-256.
4. Run it with `--smoke-test`. The result has to be correct and include the expected version, so `--smoke-test` adds `version`. The limit is 60 seconds, the one of the first run of a tool.
5. Save the preferences, check the other instances again and import every module that the next steps need.
6. Rename the current executable to `<name>.ytsd-previous.exe`, and the new one to the original name. If the second renaming fails, undo the first one.
7. Start the new version with `--after-update <file>` and `PYINSTALLER_RESET_ENVIRONMENT=1`, outside `ProcessRunner`, which would stop it when the current process ends.
8. The new version writes that file, with its version, when its window is open and processing events. The current process then ends without saving the preferences again.
9. If the new process ends before, or does not confirm within 60 seconds, stop it, delete its file, restore the original name and explain it. The current window continues to work.

The new version deletes `<name>.ytsd-previous.exe` when Windows allows it, for up to 10 seconds, and tries again at every start. It also deletes the interrupted downloads. Only files with those exact patterns and the name of the running executable are deleted.

| Alternative | Why not |
|---|---|
| A separate updater program | One more unsigned executable that replaces files, which is more suspicious for an antivirus |
| A script that waits and replaces | The same, and it cannot restore the previous version if the new one fails |
| Replacing at the next start | The user does not see the result, and a failure appears when they want to use it |
| Asking for elevation | Changes the trust in an unsigned file, and the application never needs it |

If the computer turns off between the two renamings of step 6, there is no file with the original name. The previous version is next to it and works; `docs/UNINSTALL.md` and `docs/usage.md` explain how to rename it.

### Other instances

Another window of the same executable would fail after the replacement, because it could not import from its file. Each instance keeps a lock on a free byte, of 64, of `%LOCALAPPDATA%\YouTubeSmartDownloader\instances.lock`, with `msvcrt.locking`. Windows releases it if the process ends in any way. To update, the application has to be able to lock the other 63 for a moment. If it cannot, or the file cannot be used, it does not update. `--smoke-test` does not take a byte.

### Previous version

It is kept only until the new one confirms. That covers the failure that the user cannot solve, a version that does not start. Keeping it longer would need another button, about 20 MB, and a preferences format that older versions can read. Any earlier version is still on GitHub.

### Values

All of them are internal: technical timeouts and limits, not settings. Six hours of cache and the 60 seconds of the first run already have a constant and are reused. The confirmation of the new version (60 seconds), the deletion of the previous one (10 seconds) and the 64 instances get a named constant in `app_update.py`. The limit of the download is the one of the tools.

## Relation with other work

- **Pull Requests 97, 98, 99 and 102, for version 0.4.2:** `choose-audio-quality` modifies the requirements "Advanced settings" and "Local preferences" of `desktop-interface`. This Change only adds requirements with new names, so no requirement is in both and they can be archived in any order. The implementation starts after those Pull Requests, because they change the same window and `settings.py`.
- **A release started with "Run workflow":** it does not affect this Change if it still publishes a `vX.Y.Z` tag, the same file names and an immutable release with all its files from the first moment. A test of the workflow checks the names that the application expects.
