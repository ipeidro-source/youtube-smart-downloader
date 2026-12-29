## Verified

In the code of #89: `write_report` saves the same text in `.ytsd-reports/<session>.json`, in `download-report.json` of the destination and, with a subfolder, in another `download-report.json` inside it. No code reads them back. The name in `.ytsd-reports` has the time in UTC and random characters.

## Decisions

### A visible folder

| Option | For | Against |
|---|---|---|
| **Visible folder with one file for each session (proposed)** | Nothing is lost, and the videos are not mixed with the reports | One more level to open |
| One loose file for each session | Visible at first sight | The default destination is the Downloads folder, and it would get one more file for every download |
| One file that grows | Only one file | Adding text breaks the JSON, so the whole file must be rewritten after each video. A failure would affect every session |

### Date and time

It says which session it is and sorts by itself. A number such as `(1)` says neither. Colons are not valid in a Windows name, so the time has hyphens. The time is local, because the user reads it. When clocks go back, or two sessions start in the same second, the name can repeat, and then a number is added.

### Without the other copies

Keeping `.ytsd-reports` or `download-report.json` would save each report two or three times, and the second one would again look overwritten. With a list, the subfolder has its videos and the report is one level above, where the user chose the destination.

### Old files

They are not moved: they belong to the user, and moving them can fail halfway. The old `download-report.json` can look like the last session, but its folder shows a newer one next to it. The usage guide says that it can be deleted.

## Notes for the implementation

- The name must be reserved by creating the file, not only by checking that it does not exist. The later updates replace that file.
- `write_report` finds the destination from the path of the report; that is not needed any more.

## Relation with the other Changes

`unify-download-archives` and `choose-audio-quality` do not modify the same requirements, so the three can be archived in any order.

## Implementation notes

- If the report cannot be created, the session fails before any request, and the log shows no report path.
- If the disk fills up just after the name is reserved, an empty report remains. The session shows the error and no other file is affected.
