# Privacy policy

YouTube Smart Downloader is maintained by **ipeidro**, GitHub account [@ipeidro-source](https://github.com/ipeidro-source). Contact and support are available through [GitHub Issues](https://github.com/ipeidro-source/youtube-smart-downloader/issues). Do not post personal data, cookies, credentials or signed media URLs in public issues.

## Application data

The application has no account system, application backend, advertising or telemetry. Preferences, a cache of the releases of the tools and of this application published on GitHub, and the last update error of each tool are stored locally under `%APPDATA%\YouTubeSmartDownloader`. That error keeps only the package, the date and a short message without paths or URLs, and it is removed when that tool is updated or found up to date. Downloaded media, audio and subtitles, reports, archives and resumable work files are stored in the destination selected by the user.

On Linux, the folders called `YouTubeSmartDownloader` are in `~/.config` (preferences and errors), `~/.cache` (releases) and `~/.local/share` (tools), or in the ones of the variables `XDG_CONFIG_HOME`, `XDG_CACHE_HOME` and `XDG_DATA_HOME`. On macOS, they are in `~/Library/Application Support` and `~/Library/Caches`.

Local logs and reports can contain video URLs, IDs, titles, selected formats, filesystem paths and error messages. Interrupted download metadata may contain temporary signed media URLs; successful downloads remove their work files. These files are not uploaded to the maintainer. The tools that the application downloads, with your confirmation, are stored under `%LOCALAPPDATA%\YouTubeSmartDownloader\tools` with a small state file for each one. That file keeps which copy you chose, the previous one, and the version, channel and SHA-256 of the files of each downloaded copy. It contains no paths or personal data. `%LOCALAPPDATA%\YouTubeSmartDownloader\instances.lock` is an empty record that only tells whether other windows of the application are open. The application does not intentionally store passwords, authentication cookies or API keys, and ignores global yt-dlp configuration.

## Network connections

- At startup, the application checks installed tool versions and available impersonation profiles locally. If it uses tools that it downloaded itself, it automatically asks the public GitHub API (`api.github.com`), without an account, which releases of those tools exist. If a required tool is missing, it asks the same for that tool. The answer is reused for up to six hours. Nothing is downloaded or changed by these checks, and they do not send the download URL to anyone. Tools that you installed yourself are not looked up.
- At startup, the Windows executable also asks the public GitHub API, without an account, which versions of this application exist, even if you use your own tools. The answer is reused for up to six hours. You can turn it off with "Look for new versions at startup" in the advanced settings. "Check for updates", in the About window, asks again each time. Nothing is downloaded by these checks.
- "Update now" in the notice of a new version downloads the executable and its checksums from its release on GitHub (`github.com` and `release-assets.githubusercontent.com`). GitHub receives normal network information, such as the public IP address, and the requested version. The new version is stored next to the current executable and replaces it, without Windows elevation. "What is new" opens the page of the release in your browser.
- When the user starts a download, yt-dlp contacts YouTube and the related extraction, media-delivery and supporting services it requires. Those services receive the requested URLs and normal network information, such as the public IP address.
- Installing, updating or reinstalling tools, and "Try latest" in the Tools window, contact GitHub (`api.github.com`, `github.com` and `release-assets.githubusercontent.com`). They cover yt-dlp, Deno and FFmpeg (including ffprobe), and download files only after you confirm. GitHub receives normal network information, such as the public IP address, and the requested release. These operations do not modify PATH or request Windows elevation. Going back to a previous copy does not use the network.
- This version does not run winget. If you installed a tool with winget, the application can use it, but does not update it.
- If the user downloads the application or reports an issue on GitHub, GitHub processes those interactions. Windows may separately contact certificate-validation, SmartScreen or other security services according to the operating system's settings.

Third-party policies apply to those services: [Google/YouTube](https://policies.google.com/privacy), [GitHub](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org) and [Deno](https://deno.com/privacy).

Browser impersonation changes the network connection characteristics yt-dlp presents to the destination service. It does not import a browser account, personal profile, cookies or browsing history. The chosen browser family is stored in local preferences and session reports.

## Control and deletion

You can decline the installation or updates of the tools and the updates of the application, install tools manually, or use working tools when an update query fails. The startup check of new versions of the application can be turned off in the advanced settings. There is no switch for the startup check of the tools. Network access is required for online downloads.

Use the [uninstallation instructions](UNINSTALL.md) to remove preferences, caches, downloaded tools and the executable. Downloaded files remain under your control. Deleting partial work files prevents their resumption; deleting archives removes the record used to avoid repeat downloads. No server-side application account or maintainer-held user dataset exists to delete.
