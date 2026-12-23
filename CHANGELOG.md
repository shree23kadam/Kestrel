# Kestrel release history

## [v5.6.1 - Handoff removal and pairing fixes](https://github.com/shree23kadam/Kestrel/releases/tag/v5.6.1)

- Retain durable removal decisions without losing lost-acknowledgement recovery; recheck ownership before browser cancellation.
- Validate paired origins, preserve shortcut forwarding and handle missing downloads permission.
- Remove dormant click interception; defensively handle torrent reconfiguration and thread-start failures.
- Shared extension 5.2.2; existing profile and extension identity retained.


## [v5.6.0 - Torrent selection and browser ownership](https://github.com/shree23kadam/Kestrel/releases/tag/v5.6.0)

- Select local torrent and magnet files; verify selected completion and clean skipped output.
- Recover durable ownership, retry browser cancellation, support exclusions and one-download bypass.
- Update the shared extension to 5.2.1 while preserving its identity; detach native launch from messaging pipes.
- Include unified output controls, compact concurrency, completion actions and experimental scheduling in Settings.
- Preserve queue and settings; reload the unpacked extension once. See verification for remaining coverage limits.

## [v5.4.0 - Transfer scheduling and integrity](https://github.com/shree23kadam/Kestrel/releases/tag/v5.4.0)

- Keep the 5.3.0 request ramp and retry behavior by default. Additional Smart scheduling is opt-in.
- Fix a race that could duplicate data when a slower worker saved part of a range during a retry.
- Retry brief Windows staging file sharing conflicts.
- Add optional Smart scheduling for small requests and uneven adapters, a time limit for speed caps and mirror validation.
- Keep the shared 5.1.0 extension, existing profile and download queue. No migration required.

## [v5.4.0 - Transfer scheduling and integrity](https://github.com/shree23kadam/Kestrel/releases/tag/v5.4.0)

- Keep the 5.3.0 request ramp and retry behavior by default. Additional Smart scheduling is opt-in.
- Fix a race that could duplicate data when a slower worker saved part of a range during a retry.
- Retry brief Windows staging file sharing conflicts.
- Add optional Smart scheduling for small requests and uneven adapters, a time limit for speed caps and mirror validation.
- Keep the shared 5.1.0 extension, existing profile and download queue. No migration required.

## [v5.3.0 - Download compatibility](https://github.com/shree23kadam/Kestrel/releases/tag/v5.3.0)

- Simplify New download while keeping network selection and unpack options accessible. Advanced transfer options are collapsible.
- Reject HTML error pages disguised as files and preserve intentional web page downloads.
- Identify Kestrel consistently on both HTTP transports.
- Stage ZIP and TAR downloads when a server cannot supply the ranges needed for streaming extraction.
- Decode gzip, deflate and Brotli HTTP bodies on full downloads. Keep archive bytes intact for ordinary compressed files.
- Fetch dynamic JSON and HTML in one request after probing to avoid mixing different responses.
- Give clearer guidance for refused links and empty responses. Keep TLS and file consistency checks enabled.

The universal browser extension remains at 5.1.0. Existing shared-folder installations need no reinstall.

## [v5.2.0 - Bulk history management](https://github.com/shree23kadam/Kestrel/releases/tag/v5.2.0)

- Check for updates directly above the version number in the sidebar on every screen.
- Select individual completed or failed history entries, or select all. Remove selected records in one action after confirmation, keeping downloaded files and folders.
- Validate selected records under the manager lock; reject stale selections and leave queued or active downloads intact.
- Keep the universal extension at version 5.1.0 with identical files across this desktop-only update.

## [v5.1.0 - Universal extension and stable updates](https://github.com/shree23kadam/Kestrel/releases/tag/v5.1.0)

- Keep the browser extension in a shared folder with its own version and preserve its files during desktop-only upgrades. Older installers in this series must never downgrade a newer extension.
- Show the connected desktop version in the extension popup, using the stable loopback handoff protocol.
- Validate stable release versions numerically and support direct updates across patch, minor and major releases with installer integrity verification.
- Adopt Semantic Versioning for future stable releases.
- Integrate IPv4 and IPv6 connection routing improvements, HTTP/1.1 fallback after transport refusals and adaptive backoff for HTTP 429 and 503. Servers must authorize each adapter for signed links.

## [v5.0.2 - Connection and update improvements](https://github.com/shree23kadam/Kestrel/releases/tag/v5.0.2)

- Resolve redirect endpoints independently for each network adapter and verify matching strong validators and file sizes before combining redirected ranges.
- Continue on an authorized adapter when another receives HTTP 403. Explain expired or IP-restricted links clearly and correct stored malformed error messages.
- Add a Check for updates button in Settings. Verify the GitHub installer SHA-256 and size, save the queue and verify installed startup before removing an older installation.
- The installer maintains a shared browser extension folder for future upgrades. Reload the unpacked extension after updating.

## [v5.0.1 - Stability fixes](https://github.com/shree23kadam/Kestrel/releases/tag/v5.0.1)

Update both the Windows app and Send to Kestrel. Disable the older extension and refresh existing tabs. The desktop queue stays in the existing profile. A new unpacked extension starts with manual capture.

- Brave waits for a queued job before clearing a paused download. Closing review resumes the browser copy. Direct clicks fall back to Brave if Kestrel is unavailable.
- Skip lists now recognize full URLs, trailing slashes and ports.
- Batch entry ignores blank lines, trims duplicates and rolls back on errors. Scan exclusions apply only to individual jobs.
- Changing a source clears its old scan exclusion and browser filename hint.
- PDF responses with script filenames receive a PDF extension. TAR.GZ extraction uses the same folder name across modes.
- Strict ZIP previews include archive space. Plain files report an output scan, and failed checksums no longer leave a pending scan message.

## [v5.0.0 - Security series](https://github.com/shree23kadam/Kestrel/releases/tag/v5.0.0)

### Microsoft Defender protection

- Standard scans finished output before Kestrel moves it into place. This is the default.
- Strict stages and scans complete archives before extraction, then scans the extracted files. Allow disk space for both.
- Off skips Kestrel’s optional scan. Choose a one-time exclusion on the download form or in browser review. Windows security settings stay under your control.
- A detection or scan error blocks publication and allows retry. Defender must be available for protected jobs.

The new navy, teal and gold interface uses a shared outlined wordmark in the desktop app and browser extension. Automatic output preserves filenames for ordinary files. Existing 4.x queues and preferences carry over. Quit earlier builds before installing. Windows x64 builds are unsigned.


## [v4.1.1 - Microsoft Defender protection](https://github.com/shree23kadam/Kestrel/releases/tag/v4.1.1)


- Standard scans finished output before Kestrel moves it into place. This is the default.
- Strict stages and scans complete archives before extraction, then scans the extracted files. Allow disk space for both.
- Off skips Kestrel’s optional scan. Choose a one-time exclusion on the download form or in browser review. Windows security settings stay under your control.
- A detection or scan error blocks publication and allows retry. Defender must be available for protected jobs.

The new navy, teal and gold interface uses a new uppercase Pricedown wordmark. Automatic output preserves filenames for ordinary files. Existing 4.0.x queues and preferences carry over. Quit earlier builds before installing. Windows x64 builds are unsigned.

## [v4.0.17 - Adaptive Google Drive streaming](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.17)

Google Drive ZIP downloads now start with a continuous validated response and switch to parallel range requests when measured throughput drops below the threshold. Kestrel retains the downloaded prefix, avoids redundant persistent checkpoints for these date-validated jobs and preserves ZIP integrity validation.

## [v4.0.16 - Adaptive range requests and a redesigned dashboard](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.16)

Set a ceiling of up to 32 parallel range requests on eligible files. Kestrel can use multiple adapters for supported Google Drive ZIP downloads, preserves file extensions in download-only mode and uses a new dashboard with live speed and adapter information.

## [v4.0.15 - Adaptive downloads and parallel ZIP extraction](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.15)

Automatic compares HTTP/1.1, HTTP/2 and HTTP/3 on large HTTPS transfers. Kestrel adjusts worker counts as speeds change, passes completed blocks to the writer earlier and decodes eligible ZIP entries in parallel.

## [v4.0.14 - Separate CPU pools for large downloads](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.14)

Large transfers use separate CPU pools for network reads and ordered writes with hashing. Smart targets eight requests and Max targets twelve on eligible files and streaming archives.

## [v4.0.13 - Connections panel and ZIP selection fixes](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.13)

The Connections panel shows HTTP 403 when a server refuses an adapter. Selective ZIP extraction stops parallel reads at the block containing the next unselected file.

## [v4.0.12 - Direct Brave capture and cleaner ZIP folders](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.12)

Hand eligible archive and installer clicks to Kestrel before Brave starts a download. Direct ZIP extraction uses the server filename or link name. Atlas.2.zip becomes Atlas.2, and an existing folder gets a numbered copy such as Atlas.2 (1).

## [v4.0.11 - Multi-network quick setup](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.11)

Select multiple adapters and refresh connections right in the compact prompt. Choose from five output options and six connection strategies. Kestrel asks again when a remembered adapter is missing.

## [v4.0.10 - Compact download windows](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.10)

Confirm a new download or open the finished file without bringing up the full dashboard. Group preferences by tab and choose whether future transfers should start with your defaults.

## [v4.0.9 - Paired browser capture](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.9)

Pair the browser extension with Kestrel to hand off eligible downloads. Use the matching extension and review capture preferences in the browser.

## [v4.0.8 - Live connection editing](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.8)

Add or remove adapters during compatible file and ZIP transfers without stopping the job. When a range slows to a trickle, Kestrel can retry just the missing tail to reduce repeated data.

## [v4.0.7 - ZIP folder tree and cancellation](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.7)

Expand folders and select files by directory instead of scrolling through full archive paths. Cancel a running or paused transfer directly from its controls.

## [v4.0.6-hotfix - Parallel reads for selected ZIP files](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.6-hotfix)

Fetch multiple ranges inside a selected ZIP entry while respecting its boundary. The dashboard identifies adapters refused with HTTP 403. This separately archived hotfix displays 4.0.6 in the app.

## [v4.0.6 - File removal choices and live progress](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.6)

Remove a transfer record while keeping its files, or explicitly choose to delete the output. The dashboard shows when the transfer display last updated.

## [v4.0.5 - Continuity during reconnects](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.5)

Keep a healthy ZIP stream running when another adapter goes offline and returns. A change on a secondary connection no longer forces that stream to start over.

## [v4.0.4 - Connection fallback](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.4)

Continue on an accepted connection when the host returns HTTP 403 on another. Kestrel skips the refused route for that transfer. The host still controls which networks can access the file.

## [v4.0.3 - Refresh without losing your place](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.3)

Connect a hotspot or cable and refresh the adapter list without retyping your URL. A naming conflict in the Refresh handler is resolved. Both installer and standalone builds are available.

## [v4.0.2 - Connection refresh preview](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.2)

Rescan adapters directly from the download form while keeping your inputs. This archive contains the standalone build. Choose 4.0.3 for the corrected Refresh action and Windows installer.

## [v4.0.1 - Remembered appearance](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.1)

Choose light or dark mode once and keep it across launches. Light mode now stays selected when you reopen the app.

## [v4.0.0 - A new download dashboard](https://github.com/shree23kadam/Kestrel/releases/tag/v4.0.0)

Review browser downloads, monitor connections and set a shared speed limit from the redesigned desktop app. Choose whether Kestrel starts with Windows. The 4.x series focuses on downloads and retires experimental Steam routing.

## [v3.1.1 - Continuous routing preview](https://github.com/shree23kadam/Kestrel/releases/tag/v3.1.1)

Keep experimental Steam cache routing active between downloads without a time or data cap. Stop manually, exit Steam or Kestrel, or disconnect a selected adapter to end routing. System routes affect other apps using those IPs. Mobile charges may apply.

## [v3.1.0 - Steam cache monitor preview](https://github.com/shree23kadam/Kestrel/releases/tag/v3.1.0)

See active Steam cache connections and adapter traffic in one view. Experimental IPv4 routes require administrator approval and affect other apps using the same IPs. Steam chooses its connections. This preview ended with the 4.0 redesign.

## [v3.0.1 - A unified Kestrel identity](https://github.com/shree23kadam/Kestrel/releases/tag/v3.0.1)

Find the same name across setup, documentation and browser tools. Use the matching extension to send links to the desktop app.

## [v3.0.0 - Windows installer](https://github.com/shree23kadam/Kestrel/releases/tag/v3.0.0)

Install Kestrel for your Windows account and launch it from the Start menu. Choose a desktop shortcut during setup. Original project code is available under MIT.

## [v2.6.0 - Overlapping disk writes](https://github.com/shree23kadam/Kestrel/releases/tag/v2.6.0)

Keep large file transfers moving with up to eight writes in flight. Small downloads use fewer workers. Kestrel checks write lengths before checkpointing.

## [v2.5.0 - Native range planning](https://github.com/shree23kadam/Kestrel/releases/tag/v2.5.0)

Group neighboring byte ranges with the new C++ planner. The portable planner remains available as a fallback. Parity tests check that both planners agree.

## [v2.4.0 - Selective ZIP downloads and data controls](https://github.com/shree23kadam/Kestrel/releases/tag/v2.4.0)

Pick the ZIP entries you need and set adapter speeds and daily or monthly allowances. Try native HTTP/2 or HTTP/3 for HTTPS ranges. Optional torrent transfers use one unmetered interface and can upload data and expose your IP to peers.

## [v2.3.0 - Automatic output and link recovery](https://github.com/shree23kadam/Kestrel/releases/tag/v2.3.0)

Let Kestrel choose between a saved file and direct ZIP extraction. Replace an expired URL with identity checks before reuse, retry a password or choose a scheduling strategy.

## [v2.2.1 - Streaming Zstandard ZIPs](https://github.com/shree23kadam/Kestrel/releases/tag/v2.2.1)

Extract Zstandard ZIP entries while downloading. Stored and Deflate entries work in the same streaming workflow.

## [v2.2.0 - Multipart extraction](https://github.com/shree23kadam/Kestrel/releases/tag/v2.2.0)

Bring split RAR and 7z volumes together in Advanced mode. Enter the parts in order and supply a password if needed. Reserve space for both the archive and its contents.

## [v2.1.0 - Adaptive scheduling](https://github.com/shree23kadam/Kestrel/releases/tag/v2.1.0)

Let each independent connection ramp up at its own pace. Shared gateways use a common request pool and range sizes adapt between 512 KiB and 4 MiB.

## [v2.0.1 - Numbered copies](https://github.com/shree23kadam/Kestrel/releases/tag/v2.0.1)

Keep both downloads when a file or folder name is already in use. History shows the destination Kestrel chose.

## [v2.0.0 - Desktop dashboard and queue](https://github.com/shree23kadam/Kestrel/releases/tag/v2.0.0)

Plan a queue with scheduled starts, speed limits and data budgets. Review transfer reports, switch themes and send links from your browser.

## [v1.0.0 - Multi-network downloads](https://github.com/shree23kadam/Kestrel/releases/tag/v1.0.0)

Split one file across multiple IPv4 connections and pause individual adapters as needed. Extract ZIP entries as they arrive or verify a saved file against its publisher's SHA-256.
