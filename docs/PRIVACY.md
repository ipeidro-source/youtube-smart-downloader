# Privacy policy

YouTube Smart Downloader is maintained by **ipeidro**, GitHub account [@ipeidro-source](https://github.com/ipeidro-source). Contact and support are available through [GitHub Issues](https://github.com/ipeidro-source/youtube-smart-downloader/issues). Do not post personal data, cookies, credentials or signed media URLs in public issues.

## Application data

The application has no account system, application backend, advertising or telemetry. Preferences, the tool-update cache and the last update error of each tool are stored locally under `%APPDATA%\YouTubeSmartDownloader`. That error keeps only the package, the date and a short message without paths or URLs, and it is removed when that tool is updated or found up to date. Downloaded media, reports, archives and resumable work files are stored in the destination selected by the user.

Local logs and reports can contain video URLs, IDs, titles, selected formats, filesystem paths and error messages. Interrupted download metadata may contain temporary signed media URLs; successful downloads remove their work files. These files are not uploaded to the maintainer. If you use "Try latest", the downloaded yt-dlp copies and a small state file are stored under `%LOCALAPPDATA%\YouTubeSmartDownloader\tools\yt-dlp`. The state file keeps which yt-dlp you chose, the previous one, and the version, channel and SHA-256 of each downloaded copy. It contains no paths or personal data. The application does not intentionally store passwords, authentication cookies or API keys, and ignores global yt-dlp configuration.

## Network connections

- At startup, the application checks installed tool versions and available impersonation profiles locally and may automatically query the configured winget source for newer versions. It also asks winget which packages are pinned, and never changes those pins. Its short-lived cache can avoid a new query. These checks do not send the download URL to the maintainer.
- When the user starts a download, yt-dlp contacts YouTube and the related extraction, media-delivery and supporting services it requires. Those services receive the requested URLs and normal network information, such as the public IP address.
- Installing or updating tools, after confirmation, contacts winget and the package distribution services. The affected packages are yt-dlp, FFmpeg (including ffprobe) and Deno. These operations may modify PATH or request Windows elevation through their installers.
- "Try latest" in the Tools window contacts GitHub (`github.com` and `release-assets.githubusercontent.com`) to find the latest official yt-dlp release, and downloads it only after a second confirmation. Reinstalling a damaged copy downloads it from the same place. GitHub receives normal network information, such as the public IP address, and the requested release. The application never contacts GitHub at startup, when it checks for updates or when you go back to a previous copy.
- If the user downloads the application or reports an issue on GitHub, GitHub processes those interactions. Windows may separately contact certificate-validation, SmartScreen or other security services according to the operating system's settings.

Third-party policies apply to those services: [Google/YouTube](https://policies.google.com/privacy), [Microsoft/winget](https://privacy.microsoft.com/privacystatement), [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org) and [Deno](https://deno.com/privacy). Package download hosts are selected by the relevant winget manifest or upstream tool and may change.

Browser impersonation changes the network connection characteristics yt-dlp presents to the destination service. It does not import a browser account, personal profile, cookies or browsing history. The chosen browser family is stored in local preferences and session reports.

## Control and deletion

You can decline tool installation or updates, install tools manually, or use working tools when an update query fails. Current releases do not expose a separate switch to disable startup update discovery. Network access is required for online downloads.

Use the [uninstallation instructions](UNINSTALL.md) to remove preferences, caches, downloaded yt-dlp copies and the executable. Downloaded files remain under your control. Deleting partial work files prevents their resumption; deleting archives removes the record used to avoid repeat downloads. No server-side application account or maintainer-held user dataset exists to delete.
