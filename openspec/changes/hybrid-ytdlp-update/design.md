# Design

## Evidence

Checked on DEV-01 on 2026-12-20 with read-only queries (winget 1.30.320) and the source of yt-dlp 2026.10.26:

- The yt-dlp in the development virtual environment is ahead of the winget copy in PATH, as reported in #14.
- According to its help, a normal winget pin does not stop `winget upgrade` when the package is named explicitly. The application names it explicitly.
- `winget pin list` accepts `--id` and `--exact`. Without pins it exits with code 0 and prints a sentence instead of a table.
- The latest stable and nightly releases both publish `yt-dlp.exe` and `SHA2-256SUMS`. Nightlies come from the separate official repository `yt-dlp/yt-dlp-nightly-builds`.
- yt-dlp warns when its own version is older than 90 days, because upstream guarantees a stable release at least that often.

A real pin was then created, read and removed on DEV-01 by the maintainer on the same date. Output for PR 2, with the prompts removed:

`winget pin add --id yt-dlp.yt-dlp -e`

```text
Found yt-dlp [yt-dlp.yt-dlp]
Pin added successfully
```

`winget pin list`

```text
Name   Id            Version    Source Pin type
-----------------------------------------------
yt-dlp yt-dlp.yt-dlp 2026.10.26 winget Pinning
```

`winget list --id yt-dlp.yt-dlp -e --source winget`, while pinned

```text
Name   Id            Version    Available
------------------------------------------
yt-dlp yt-dlp.yt-dlp 2026.10.26 2026.12.12
```

`winget pin remove --id yt-dlp.yt-dlp -e`

```text
Found yt-dlp [yt-dlp.yt-dlp]
Pin removed successfully
```

This shows that:

- The exact id appears as a whole word in the pin table, so the detection rule below works with this output.
- `winget list` still offers the update of a pinned package. The pins must therefore be read separately; a missing update cannot be used as a sign of a pin.

The maintainer then repeated the query on DEV-01 through a pipe, as the application does: `subprocess.run(['winget', 'pin', 'list', '--disable-interactivity'], capture_output=True, text=True, encoding='utf-8')`. Both cases exit with code 0.

With a pin:

```text
Name   Id            Version    Source Pin type
-----------------------------------------------
yt-dlp yt-dlp.yt-dlp 2026.12.12 winget Pinning
```

Without pins:

```text
There are no pins configured.
```

The format is the same as in the console, and the id is not shortened. The tests of the pin parser use these two outputs.

## Decisions

### One resolved yt-dlp

`tools.py` resolves yt-dlp once and the rest of the application receives the absolute path. Today `probe()` uses `shutil.which`, while the engine and the impersonation query launch the bare name, so Windows may resolve it differently.

The state file records the source the user chose:

| Chosen source | Active executable |
|---|---|
| None (default) | First copy in PATH, as today |
| App-managed | The recorded managed file |
| winget | The winget copy, even if another copy comes first in PATH |

The explicit winget source is needed because, in a case like DEV-01, "return to winget" through PATH would activate the foreign copy. PATH itself is never modified. The path stays fixed during a download session.

### Origin

| Origin | Condition |
|---|---|
| App-managed | Inside the managed folder and recorded in its state file |
| winget | Inside the winget package folder for `yt-dlp.yt-dlp`, after resolving links (current rule) |
| Other PATH copy | Anything else, such as a virtual environment, pip or a manual copy |

All copies in PATH are listed, and entries that resolve to the same file count once. The winget copy is queried even when it is not active. Otherwise the DEV-01 case would show no notice at all.

### Pins

`winget pin list` is the only source of truth. The application does not keep its own list and does not distinguish who created a pin.

- Pins are read when the notice is prepared and again just before "Update now" runs, so a pin added in between is respected. They are not taken from the six-hour cache.
- Detection is conservative and does not depend on columns, headers or language. If the output contains the exact package id as a whole word, the package counts as pinned. A whole word is delimited by spaces or line ends and compared without regard to case, so a longer id that contains it does not count.
- When in doubt the package is excluded: an id that appears for any other reason also counts as pinned, and the cost is only a postponed update.
- Exit code 0 without the id means "not pinned". If the command fails, the pins are unknown and nothing is updated: updating could override a decision of the user.
- This Change never creates, changes or removes pins.

### Version comparison

Versions are compared as numeric tuples, component by component. yt-dlp uses the same rule in its own updater.

| Catalog (stable) | Managed | Result |
|---|---|---|
| `2026.12.12` | `2026.12.12` | Equal: return offered |
| `2026.12.12` | `2026.12.06` | Catalog newer: return offered |
| `2026.12.12` | `2026.12.11.232715` | Catalog has a later date: return offered |
| `2026.12.12` | `2026.12.12.232715` | Nightly counts as newer: not offered |

On the same date the nightly counts as newer because it has one more component. The stable may lack a fix that the nightly has, so the application waits for a stable with a later date. If either version does not have the expected format, they are not comparable and nothing is offered.

### Return to winget

- It uses the catalog information that startup discovery already gets from winget. It adds no GitHub query.
- If the installed winget copy is older than the managed one, returning first updates it through winget, and installs it if it is missing. The dialog says so.
- If that update is needed but the package is pinned, or the pins cannot be read, the return is not offered. An installed winget copy that is already recent enough can be activated even if pinned.
- The managed copy stays active until the winget copy has been checked and is not older. It is then kept as the previous source.
- "Return to winget" is separate from "Update now", which never changes the chosen source.
- "Use the winget copy", in the advanced section, follows the same rules while the active managed copy is usable. If the winget copy is older, it is updated first. If it cannot reach the managed version, because the catalog is behind, a pin prevents it, the update fails or the versions are not comparable, nothing changes and the reason is shown. Unlike the notice, the action is always visible, so it has to explain why it cannot proceed.
- Two cases can activate an older winget copy, because the user sees the version or already had it: the damaged copy dialog, and "Go back" when winget was the previous source.

Proposed text, to be refined in the implementation:

> You are using a copy of yt-dlp downloaded by this application. Windows' package manager (winget) now offers version X, which is the same or newer.
>
> **Return to winget:** the application stops using its own copy and goes back to the one winget keeps up to date.
>
> **If you don't:** you stay on version Y. The application will not tell you about newer versions of its own copy, so you may only notice when downloads start to fail.

### Age of the managed copy

The tool view warns when the date in the managed version is more than 90 days old, the same threshold yt-dlp uses. It is calculated locally, for stable and nightly, and suggests "Try latest". A date in the future produces no warning.

### Managed channel

- **Source.** Only `yt-dlp/yt-dlp` (stable) and `yt-dlp/yt-dlp-nightly-builds` (nightly), over HTTPS including redirects. The release tag is resolved first, and both files are downloaded from that tag so that they cannot belong to different releases.
- **Consent.** "Try latest" uses stable unless the user chose nightly in the advanced section. It queries GitHub and then shows channel, version and source for confirmation before the executable is downloaded.
- **Verification on installation.** Download to a temporary file in the managed folder with a size limit, timeouts and cancellation. Compare the SHA-256 with the exact `yt-dlp.exe` entry. Only then run `--version` and compare it with the release tag.
- **Verification in use.** Every `probe()` computes the SHA-256 of the active managed file and compares it with the recorded one before running it. Any difference makes it altered. This includes a manual `yt-dlp -U`: the new file may be legitimate, but the application did not verify it and its record no longer describes it.
- **Location.** `%LOCALAPPDATA%\YouTubeSmartDownloader\tools\yt-dlp\`, with one folder per channel and version. The files are too large for the roaming `%APPDATA%`, and separate folders avoid replacing an executable that is in use.
- **Activation.** An atomic replacement of the state file, which records the chosen source, the previous source and the SHA-256 of each managed file.
- **Retention.** The active and the previous managed versions are kept. Older ones are deleted only after a successful activation.
- **Rollback.** "Go back" returns to the previous source after checking it. The replaced source becomes the previous one, so the action can be undone.
- **Damaged sources are not kept.** A damaged managed copy never becomes the previous source, because going back to it would only fail. The previous source recorded before it stays.
- **Unreadable state file.** It counts as a damaged managed copy. Falling back to PATH would change the yt-dlp in use without telling the user.
- **Stored versions.** If the confirmed version is still stored and intact, it is activated without downloading it again.
- **HTTP client.** Python standard library, so no new dependency.

### Damaged managed copy

Downloads are blocked and a dialog explains the problem. "Use the winget copy (version X)" is preselected, so one click or Enter solves it. X is the version of the installed copy, which can be older than the damaged one. The dialog also offers to reinstall the managed copy and, if there is a usable one, the previous source. Reinstalling downloads the same version, which the button names. If the state file is unreadable the version is unknown, so the dialog offers the latest stable one through "Try latest" and its confirmation.

If there is no usable winget copy, that option does not appear and nothing is preselected. The application never switches by itself, because that would hide a version change.

**Limit between PR 3 and PR 4.** PR 3 includes only the activation of the installed winget copy from this dialog, whatever its version, without updating or installing anything through winget. The "Use the winget copy" action of the advanced section, the version comparison, the update through winget before returning and the return offered in the notice belong to PR 4.

### Update notice

- Shown once per session, when discovery finishes and no download or maintenance is running. It never opens over another dialog of the application.
- It lists updates that are not pinned, the return to winget when it applies, and the last update error.
- The last error is stored locally as tool, date and a short message without paths or URLs. It is cleared when an update of that tool succeeds, or when a later check finds the tool current, even if it was updated outside the application. An error alone does not open the notice; the tool view shows it.
- If winget has an update for a yt-dlp copy that is shadowed by a foreign one, the notice says that it will not change the yt-dlp in use.
- **To fix in PR 2.** `check_updates()` gives the same reason for every yt-dlp that is not a winget copy: "executable is not a recognized winget portable installation". When the active copy hides a winget one, that is misleading, because winget did install yt-dlp. The message must give the real cause: another copy comes first in PATH, so updating with winget does not change the one in use. The current text stays for the case where there is no winget copy.
- "Later" lasts until the next start. There is no "skip this version" option; a user who does not want an update can pin the package in winget.
- "Update now" counts as the confirmation, since the dialog names every package and version.

### Tool view

| Visible by default | Advanced section, collapsed |
|---|---|
| Notices: updates, damaged or old copy, shadowed copy, last error | Version, origin and path of the active yt-dlp and other copies |
| "Try latest" | Channel: stable or nightly |
| "Go back" | Pins reported by winget (read-only) |
| | "Use the winget copy" |

Default notices use plain language and do not include paths. The version selector and the hold controls will go in the advanced section when their own Change is implemented.

## Known limitations

- **No OpenPGP verification.** SHA-256 is the only check. The checksum file comes from the same release as the executable, so it detects corruption and partial tampering, but not a compromised upstream account. Upstream publishes a signature of the checksum file; checking it would need a new dependency or tool.
- **The recorded SHA-256 is not a defense against local malware.** The state file is writable by the same user. It detects damage and manual changes.
- **Managed copies get no new version notices**, because GitHub is not queried at startup. The age warning and the return to winget reduce the effect.
- **A chosen winget copy that disappears can only be restored through winget.** It is handled as a missing tool, so the application offers to install it or exit. If winget cannot install it, the way out is to delete `%LOCALAPPDATA%\YouTubeSmartDownloader`, which returns to the first copy in PATH.
- **Repairing a pinned tool ignores the pin.** If a required tool does not work and the user accepts the repair, it is reinstalled with `--force` even when its package is pinned, and the version can change. Being broken and pinned at the same time is rare, so this stays as it is.

## Discarded alternative: `yt-dlp --update-to`

yt-dlp can change its own version and channel. It was discarded because, according to its source:

- It replaces the executable in place and, on Windows, deletes the previous one a few seconds later, so there is nothing to roll back to.
- If the published checksum is missing, it still installs the file and only avoids restarting into it. This Change requires rejecting it.
- It does not update pip copies, such as the one that was active on DEV-01.
- On the winget copy it would change the file without winget knowing, so the version winget records would no longer be the real one.
- It depends on the installed yt-dlp working, which may be exactly what is failing.

Running it on a managed copy would also need the staging, checks and state described above, so it would not simplify the design.

## Pull Request split

One Change and five Pull Requests: four for implementation and one to close. Each one passes the full CI.

| PR | Scope | Depends on |
|---|---|---|
| 1 | Resolve yt-dlp once and use that path everywhere; origin, shadowed copy warning and tool view with its advanced section | This Change approved |
| 2 | Update notice, pins and last update error | PR 1 |
| 3 | Managed channel, check in every `probe()`, damaged copy dialog, rollback, age warning, hint wording, and privacy, third-party and uninstall documents | PR 1 |
| 4 | Return to winget: version comparison, notice and activation | PR 2 and PR 3 |
| 5 | Consolidate the deltas, archive the Change and close #14 | PR 1–4 accepted |

PR 1 resolves yt-dlp from PATH only. The stored source choice, the channels, the pins and the actions of the tool view arrive with the Pull Request that makes them work, so the view never shows controls that do nothing.

If a fix for a broken player is urgent, PR 3 can go before PR 2. Do not release with PR 3 but without PR 4: users of the managed copy would not be told when winget catches up.

Until PR 5, the consolidated Specifications do not include behavior that is already in main. Releases should wait for PR 5, or state which parts they include.

## Follow-up Change: winget version selection

The version selector, holds and rollback through winget leave this Change and continue in [#17](https://github.com/ipeidro-source/youtube-smart-downloader/issues/17), which will have its own Change. Its first step is to test a real rollback of the portable package on DEV-02 or Windows Sandbox:

- The exact downgrade arguments. According to its help, `winget install` tries to upgrade when the package is already installed, and `--force` performs a direct install.
- The state after a failed or cancelled version change.

That Change must keep `winget pin list` as the source of truth. PR 5 of this Change closes #14; the selector continues only in #17.

## Relation to other work

`linux-desktop-support` (unmerged branch, #9) overlaps in two points. The deltas do not edit the same text, so OpenSpec will not report a conflict. They must be resolved by hand in whichever Change is merged second:

| Overlap | Linux Change | This Change | To resolve |
|---|---|---|---|
| One resolved executable | `Tool readiness` requires the same resolved executables across the workflow, for all tools on Ubuntu | `Active yt-dlp resolution` requires it for yt-dlp on Windows | Keep one requirement with the common rule and the differences per platform |
| Verification | `Tool maintenance` covers failures of "authenticity, integrity or compatibility" verification | SHA-256 only: integrity, without authenticity | Use the same terms and do not claim authenticity where only a checksum is verified, or define how it is proven |

#11 (Windows cancellation test failing only in the full suite) can affect the CI of these Pull Requests. It is not addressed here.

## Risks

| Risk | Response |
|---|---|
| A nightly contains a regression | Never preselected; the previous source is kept for rollback |
| Antivirus removes or blocks the executable | Handled as a damaged copy |
| winget output format changes | Unrecognized versions stay unknown. Pin detection only needs the exact id. A shortened id in the output could still hide a pin, so PR 2 tests it with the real output recorded above |
| GitHub is unavailable or limits requests | The action fails with a clear message; the active yt-dlp does not change |
