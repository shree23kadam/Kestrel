# Kestrel 5.8.6 for Windows x64

**New in 5.8.6 (patch to 5.8.5; queue-compatible with 4.0.0 / 5.x, no profile migration; builds are unsigned):** Fixed reconnect/resume dropping to 0% by keeping the written-bytes meter visible during verify and adding a fast same-process verified-prefix resume anchor (cold starts/external changes still verify from byte 0; SHA-256 jobs still full-verify). Expanded archive preview/force-extract to ZIP/TAR/RAR/7Z/TAR.GZ/GZ/TAR.XZ/TAR.BZ2/TAR.ZST (file selection via Worker list) and added RAR4/RAR5 magic detection, header-name extraction, traversal/unencrypted-header safety checks, and best-effort extract-while-downloading for eligible RAR/7z/tar.* jobs with safe fallback. "Full re-check" remains the intentional slow byte-0 path.

**New in 5.8.5 (patch to 5.8.4; queue-compatible with 4.0.0 / 5.x, no profile migration; builds are unsigned):** Fixed a JavaScript syntax error in `index.html` (`SyntaxError: Unexpected token ')'` on the verify/progress bar expression) that prevented the main UI from rendering in 5.8.4. All 5.8.4 features (output mode options, archive file selection, STORE ZIP resume, verify bar, "More options in app") are preserved.
**New in 5.8.1 (queue-compatible with 4.0.0 / 5.x, no profile migration; builds are unsigned):** Shared extension refreshed to 5.2.5 — the installer now detects stale shared extension bytes and repairs them on an equal-version upgrade. The `Update Kestrel` button in the extension popup opens the styled update reminder popup instead of a browser tab.
**New in 5.8.0 (queue-compatible with 4.0.0 / 5.x, no profile migration; builds are unsigned):**
- **Hot-add-safe connection management:** Adding or refreshing a network adapter no longer restarts active downloads; adapter address changes refresh routes, and genuine required-link loss is debounced across 2 scans (≥ 6 s).
- **Preflight "Checking existing data":** Resuming or continuing a download verifies existing staged bytes (2 MiB chunk reads, sparse verified blocks, archive extraction receipts, and torrent `checking_files` progress) before fetching only missing ranges. Adopting a matching pre-existing file in the destination folder requires explicit per-download consent.
- **Update reminder popup:** Styled like Kestrel's download popups with **Update now**, **Remind later** (24 h), **Skip this version** (version-scoped), and **Close**, plus unified extension **Update Kestrel** flow.
- **Browser capture repair:** One-click **Install / repair capture** in Settings → Browser and direct navigation from the empty-state **Set up browser capture** button. Shared extension remains at `5.2.4` (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`).

New download keeps the link, destination, unpacking options and adapter picker together. Open Advanced options for request limits, transport, scheduling, archive passwords and verification. Start and Cancel stay visible when scrolling. Existing profiles and browser handoffs are unchanged.

Kestrel identifies itself to file hosts. Automatic mode checks for HTML error pages posing as files. Direct ZIP and TAR jobs can download first when ranges are unavailable. HTTP gzip, Brotli and deflate responses use a complete stream. Dynamic JSON endpoints use a full response to avoid combining different representations.

Eligible uncapped, date-validated Drive ZIP downloads start with a continuous HTTP/1.1 stream. A sustained low rate or an interrupted response switches to validated ranges while preserving the downloaded prefix. The complete ZIP still passes CRC checks before publication. Date-validated downloads skip resume checkpoints because this path cannot safely resume across jobs.

The browser extension offers Capture automatically, Ask first and Browser only, domain exclusions and a one-download bypass. Eligible public HTTP downloads pause while ownership is resolved. The browser copy is cancelled only after durable desktop acceptance; retry uncertain handoffs from the popup. Cookies and POST bodies are not transferred. Keep signed-in and browser-generated downloads in the browser.

Smart and Maximum speed adapt across selected connections for eligible range downloads of at least 16 MiB. Choose a ceiling of 1–32 requests per job. Max starts with up to eight and Smart with up to four on HTTPS. Multiple requests can share one HTTP/2 or HTTP/3 socket. Limits, file size and server behavior affect concurrency. The automatic transport compares completed ranges on each adapter. Network reads and ZIP decoding use separate CPU pools when supported.

File mode keeps the original extension from the browser, HTTP response or URL. Supply a name with an extension to override it. Experimental offset writes are optional in Maximum speed on uncapped validated downloads of at least 64 MiB. They preallocate the file, save verified out-of-order ranges and read them back for hashing. Leave this off for ordered writes.

For public Drive files, paste the file view URL or a direct binary download link. Kestrel rejects access and confirmation pages. Complete any required confirmation in your browser. An optional KESTREL_DRIVE_ACCESS_TOKEN environment variable allows a metadata-only lookup of the SHA-256 for a matching binary without a strong ETag in File mode. Use a short-lived token with minimum permissions and only on a trusted machine. The token is not stored in the job. No Google account is required for public links.

Remove keeps files by default. Check the delete option to remove the exact output shown, including an extracted folder and its contents. Windows uses the Recycle Bin where available. Removing a record discards resume information. The dashboard shows its last update and retries delayed updates automatically. No profile migration is needed.

Run **Kestrel-Setup-5.8.6.exe** to install for this Windows user, or double-click **Kestrel-5.8.6.exe** for standalone use. The installer adds Start menu shortcuts and an optional desktop shortcut. Kestrel 5.8.6 reuses the 4.0.0 profile, queue and limits. Light mode is the initial fallback. The app saves subsequent theme choices in preferences.json. Close earlier 4.x builds before starting this release. Use Connections → Refresh in New download or Edit limits to rescan without clearing your form. An empty list fills automatically when adapters appear. Versions before 4.0.0 keep independent profiles. Reapply metered limits before use. Uninstall through Windows Installed apps. Downloads and profile data remain. Remove the unpacked extension separately in your browser. Python is bundled. The desktop interface uses Microsoft Edge WebView2 Runtime. This build is unsigned. An earlier version can finish an existing transfer independently. New jobs and history stay separate.

Shares the 4.0.0 profile. Saved jobs stay with their previous versions unless copied explicitly. Includes backports.zstd and Zstandard. See LICENSE.txt and LICENSE_zstd.txt.

## Advanced extraction
Choose Download & extract. Enable Password or multiple volumes for staged archives. Enter the first URL above and remaining volumes in order.

Includes unmodified 7-Zip 26.06 by Igor Pavlov. See 7-Zip-License.txt and https://github.com/ip7z/7zip/releases/tag/26.06 for license and corresponding source.

## Adaptive scheduling

The 4.0.x queue is shared without migration. A rejected adapter disconnecting or a second adapter appearing leaves a working transfer running. Newly available connections join on the next attempt. The shared browser handoff uses loopback port 49371.

Adapters with the same IPv4 gateway may share a bottleneck. The scheduler uses recent throughput, latency and errors to distribute requests. Per-job limits apply across adapters. A paused adapter releases its allocation as requests finish.

The scheduler adjusts request sizes in powers of two from 512 KiB to 4 MiB with separate growth and shrink thresholds. When few queued blocks remain it uses short requests. An ordered read blocked by a slow request can ask another uncapped adapter for that block after 1.25–3 seconds without progress. This can increase payload usage. Rate-limited jobs skip these duplicate requests. Speed readings use the last four samples and the graph retains raw sample rates.

## Using multiple connections

Kestrel 5.6.2 can bind to IPv4 and IPv6 addresses on each selected adapter. It validates the available route before transferring ranges, retries automatic HTTP/2 or HTTP/3 refusals using HTTP/1.1, and retains the working adapters. When a server responds with HTTP 429 or 503 during range transfers, Kestrel respects its Retry-After interval and reduces parallel requests to one per adapter for that transfer. If a signed link is denied on an adapter, the server must authorize that adapter before Kestrel can use it. Refresh expired links in the browser.

1. Connect Wi-Fi and USB tethering. Check that the phone is using cellular data. Windows may call the phone connection Ethernet.
2. Add a download, paste a direct HTTP or HTTPS link, and select an existing folder. Existing files and folders are preserved. Kestrel adds (1), (2), and so on to the new copy when it finishes. The final path appears in History. Version 5.6.2 uses a separate queue from 2.0.0.
3. Select both adapters. Only the first is checked by default. For metered traffic, enter a budget in MiB beside the adapter. Blank or zero means unlimited. Leave room for overhead. The budget measures job payload, including probes and downloaded retries, and excludes protocol overhead and other apps. A crash can lose recent accounting. It is not a carrier billing limit.
4. Choose a combined speed limit per job or leave it unlimited. A future start time uses the computer's local clock. Keep Kestrel running and Windows awake. You can hide the window in the tray.
5. Check the connection counters to see which adapters fetched bytes. The scheduler adjusts request sizes and worker counts per adapter. Two routes may share a bottleneck. Speeds depend on the server, signal, disk, and CPU.

## Integrity and recovery

- **File** prefers a strong ETag or trusted SHA-256. For eligible Drive ZIPs in Smart or Maximum speed, it can also check a qualifying Last-Modified date on each range, then verify all ZIP CRCs before publication. This path restarts on interruption. Encrypted or unusually expansive ZIPs may require a supplied SHA-256 or a single stream. Strict integrity still needs a strong ETag or a trusted digest. A computed hash alone does not authenticate the file.
- **ZIP** reads the archive directory and extracts unencrypted Stored, Deflate or Zstandard (93 and 20) entries directly to a staging folder. Completed entries are checked by CRC before reuse. A partial entry keeps its CRC-verified prefix (recorded in a checkpoint during extraction, or verified against the archive prefix for files from an earlier version) and appends only the remaining bytes. A mismatched prefix is discarded.
- **TAR** streams regular files and folders from TAR, gzip, bzip2 or xz archives. It restarts extraction after interruption. Links and special entries are unsupported. Use trusted archives. TAR does not provide a checksum for each file's contents.
- Both extraction modes require byte ranges. Free space must cover extracted files. There is no full archive copy. The final name appears only after successful processing.
- Pause a single connection or the whole job. An outstanding read may finish. Already buffered data may still use your connection. **Save for later** stops the job on disk. Resume verifies supported checkpoints. After an unexpected exit, look for saved jobs and click Resume. Leave the hidden .kestrel-… staging directory in place. Removing an unfinished job deletes its partial files.
- Temporary connection failures trigger retries. If the phone changes address or a budget runs out, save the job, check the adapter list, edit limits and resume. Use Update link / password for expired links. Reuse requires matching identity. A changed source may require a fresh job.

## Reports and browser integration

**Report** opens a JSON summary. The matching .jsonl contains timestamped samples and request events under %LOCALAPPDATA%\Kestrel\4.0.0. CPU, memory and disk activity are system-wide. Request timing includes setup and time to response headers. Reports can reveal hostnames, local paths and filenames. The queue protects stored URLs with Windows DPAPI under your account. Removing a job also deletes its local reports.

For optional Brave, Chrome or Edge integration, use Settings → Open extension folder. In the browser's extensions manager enable Developer mode and select Load unpacked, then choose the Browser folder. With Kestrel open, right-click a direct link and choose Send link to Kestrel. Review the URL before starting. Browser cookies and sessions are not transferred.

## Desktop updates and universal extension

Use Check for updates above the sidebar version number to jump directly from any updater-equipped release to the latest stable GitHub release. Kestrel verifies the published SHA-256 and installer size, saves the queue, verifies startup, and removes the previous installation. Releases before 5.0.2 can migrate by installing the latest installer once.

Load the shared extension folder once: `%LOCALAPPDATA%\Programs\Kestrel\Browser`. It uses protocol 1 on port 49371 and reports the running desktop version in its popup. Its manifest version is independent of the desktop version; desktop-only releases preserve the shared extension files and browser preferences. Reload the unpacked extension in the browser if the extension itself changes, including this initial migration.

Releases follow Semantic Versioning (MAJOR.MINOR.PATCH). Stable releases use numeric versions and Git tags. Breaking compatibility increments MAJOR, compatible features increment MINOR, and compatible fixes increment PATCH.

## History

Use the checkboxes beside completed or failed History entries, or Select all. Remove selected asks for confirmation and removes the selected records while keeping downloaded files and extracted folders. Active and queued transfers are never included.

## Release checks

The executable supports --self-test for local transfer tests and --smoke for a hidden WebView2 startup check. Results are saved in the profile as self-test.log and smoke.txt. Run checks with this version closed. The build script refuses to replace published releases.

## Controls in 5.6.2

Use Edit connections on a running ranged download with a strong ETag. Add a working adapter before removing the last usable one. Requests already in flight may finish. A probe checks range support, size and ETag before joining. Mobile data charges may apply. Existing queue data is reused without migration.

Expand individual ZIP folders using the arrow or name. Check a folder to select its contents. A mixed checkbox means only some files are selected. Collapsing keeps your choices.

Cancel download stops a queued, running or paused transfer and removes its record. Partial data is kept unless you check the deletion option. Use Save for later to resume another day.

Start with Smart automatic. It uses observed throughput, latency and variability and may idle a slow shared route. Maximum requests up to four workers per adapter. Stability limits concurrency and disables duplicate rescue. Failover uses the first available route. Data saver prefers unlimited routes, then one budgeted route. Custom assigns one to four lanes per selected route. Only selected adapters may rejoin. The monitor polls about every three seconds plus adapter discovery time. A topology change saves and restarts the active transfer with its original limits. A single stream restarts at byte zero.

Auto inspects file signatures. It streams supported tagged ZIP and TAR archives and stages other recognized archives, password jobs, expected SHA-256 jobs and sources without usable ranges or validators. Staging can require space for the archive and all output. Use Advanced for multipart sets. Direct ZIP checks each completed member. Strict integrity requires a strong ETag or a publisher digest. An ETag indicates version consistency and cannot authenticate a publisher. File checkpoints store rolling SHA-256 digests at MiB boundaries, with a flush every 256 MiB for files of at least 1 GB, every 8 MiB for smaller files and on orderly stops. During transfers the writer also saves after 10 seconds at the next completed write. A crash can require fetching up to one interval again.

Payload includes prior attempts. Unique and repeated bytes describe the current attempt. Checked bytes reflect restored verified file data, matched expected hashes or ZIP member checks. Advanced mode reports archive checks separately. The JSON report keeps the most recent 60 speed samples. Range events contain adapter, start offset, requested bytes, read bytes, overlapping bytes, whether this response completed a block, and elapsed seconds.

Optional Windows settings include clipboard review for this session, Explorer integration for .url shortcuts and shutdown after a successful queue. Disable Explorer integration before moving the EXE. Save work before arming shutdown. Cancel via the countdown banner. No automatic profile migration occurs.
 
## Transfer features
The Windows x64 planner uses C++ for range sizing, per-router worker allocation and fair division of the remaining queue. Python manages network workers, adapter eligibility, retries and integrity. The portable client uses equivalent Python calculations. Direct downloads normally replenish 32 blocks per refill. Each free worker can claim up to 8 MiB. Small transfers start fewer threads. Plain HTTP can drain available socket bytes in native code. HTTPS keeps its existing TLS transports. Windows range downloads from 8 MiB use up to eight concurrent overlapped writes with explicit offsets. All writes must complete before a checkpoint is committed. The portable client uses buffered writes. The new profile starts empty. Keep previous queues and adapter limits in their original version and configure any metered limits before downloading. The rolling SHA-256 repair index still uses 1 MiB boundaries. Building the desktop requires MSVC x64 and the Windows 10 or 11 SDK as well as the existing dependencies.

## Features inherited from 2.4.0

Settings → Manage adapters sets a shared MiB/s rate and calendar allowances per adapter name. Zero is unlimited. Usage is saved about once a second to %LOCALAPPDATA%/Kestrel/4.0.0/allowances.json. Daily and monthly limits count application payload measured on this installation. They exclude other versions, browser traffic, network headers and retransmissions. Allow a safety margin for buffering, resets and abrupt shutdowns. A cap cannot recall data already requested. Rates are paced after reads. A link with insufficient budget may require increasing its limit and resuming. Use separate names for metered adapters.

As range transfers run, Kestrel automatically measures latency, throughput and variation. It reuses estimates on the same adapter and gateway for up to one hour. These samples include any throttling. No extra speed-test traffic is generated. Smart uses the Windows neighbour cache to distinguish routers where possible. Assign a group manually to override detection. Equal names share slots. Wi-Fi and Ethernet on one broadband line typically share its internet capacity.

For tagged range ZIPs choose Extract ZIP directly and Preview. The directory and nearby blocks consume data, sometimes the entire file for small archives. Estimates compare selected output with storing the entire archive plus all extracted files. They exclude filesystem overhead. ZIP selection applies only to direct ZIP mode. A changed size or entity tag cancels a stale selection.

Paste up to 100 direct URLs on separate lines with automatic names. Clipboard review is optional. For Brave, Chrome or Edge load the Browser folder from Settings as an unpacked extension. Enable notifications and click its icon to opt into automatic download prompts. The browser may finish small files first. Approving a handoff pauses the original. Cancel the original in your browser after success. Signed URLs work while valid. For logins tied to cookies, headers or POST requests keep the download in the browser. No session cookies are exported.

The default HTTP/1.1 range pool uses Windows interface pinning. Native HTTPS ranges use libcurl with source IP binding and HTTP/2 or HTTP/3 preference, with fallback. Probing and single streams use the standard transport. Selected native protocol is recorded as transport in job data when negotiated. TCP and QUIC behavior varies with server and network. For strict interface routing use Standard.

BitTorrent accepts local files and magnets. Select files after metadata loads. Multiple unmetered adapters are experimental. Peer endpoint counters are estimates and do not establish physical routing.

Open Live dashboard under Settings for a private browser session. It exposes job titles and basic pause and resume controls, binds only to loopback and requires a random token. For remote use through your own secure tunnel, forward the displayed port to the same local port on the other machine and use Copy private tunnel link on the dashboard. The browser removes the fragment on load. Close Kestrel to invalidate the session. Never publish the URL or expose the port directly.

The optional portable.py source client requires Python 3.12+. Repeated --bind addresses select IPv4 sources. Routing depends on the OS. The GUI and archive worker remain Windows-specific. Build dependencies for the desktop are in requirements-build.txt and requirements-native.txt. Install the latter into ../../build/deps240 with pip --target. Kestrel is MIT licensed. Bundled components retain their licenses.

## Version 4
Version 4 shares a profile across 4.0.x patches. Finish saved jobs in their original version. Reapply adapter allowances before downloading on a metered connection. Close earlier versions to free the browser port.
The speed ceiling is shared by HTTP payloads on the paced read paths. Short bursts, previews, other protocols and browser traffic can exceed this value. Startup is opt-in for this Windows user.
The browser toolbar controls manual, ask and automatic review. Keep the shared unpacked extension installed. Automatic review pauses eligible browser downloads and opens the confirmation form. Resume the browser copy if you dismiss the form or need authentication. Cancel it after success. A size filter excludes unknown sizes when set above zero.

A range request refused with HTTP 403 takes that connection out of the current range pool. Remaining selected connections can carry the full transfer, subject to their budgets. Check mobile allowances. If all are refused, update the link before resuming. Source identity and byte-range validation remain mandatory where applicable.

5.6.2 keeps the shared queue. Pair automatic capture by saving the trusted chrome-extension://ID in %LOCALAPPDATA%/Kestrel/4.0.0/direct-origin.txt. Remove it to restore review. A stale pairing file never blocks review or ownership requests from the extension registered in the native messaging host; automatic capture still requires an exact pairing match. Browser confirmations support multiple adapters, output and strategy. Remember stores browserPlan in the existing preferences. A missing saved network returns to confirmation. Without a saved plan the first adapter and default output apply. Manual sends still open review. Disable browser save prompts for unattended capture.
The shared extension (5.2.5) defaults to Ask first, requests the optional Downloads permission when its toolbar popup opens, and automatically clears handoffs older than 15 minutes by resuming the browser copy. "Fix stuck handoffs" in the popup clears all pending handoffs and resumes paused browser downloads without DevTools.
The shared queue remains intact. Browser settings store autoStart (off by default) and showDone (on by default). Closing the dashboard hides it to the tray. Use Save and quit to exit. Download later creates a Saved job. Enable startup under General to keep capture ready after sign-in.
Streaming extraction reserves up to two physical cores for decoding on supported Windows x64 machines. Range workers use the remaining cores. Smart and Max can prefetch 64 MiB per archive. Max favors larger requests on uncapped links. Large ZIP entries use overlapped writes. Unsupported CPU configurations use normal Windows scheduling.


## 4.0.18 filename and compatibility changes

The standalone Save file choice has been removed from the new-download and browser forms. Automatic output keeps ordinary files and recognized packaged documents intact, while detecting and unpacking archives. Server Content-Disposition takes precedence over browser and URL filename hints. Dynamic server endpoints are excluded from inferred filenames; content type supplies a missing extension when available. A range probe rejected with 405, 406, or a non-empty 416 is retried once without Range. A repeated HTTP 406 requires a refreshed direct link. No server access controls are bypassed.

Existing saved file-mode jobs retain their mode. Imported file-mode preferences are migrated to Automatic and remembered browser auto-start is turned off so users may review the new output mode.


## Interface and wordmark

The dashboard, download and completion dialogs, and browser extension use an original game-menu-inspired dark/light theme. The Kestrel wordmark is static Pricedown artwork. Barlow Semi Condensed provides headings, labels, filenames and controls. It is redistributed under SIL Open Font License 1.1; the license notices are included alongside the release and browser font assets. The supplied Pricedown desktop license covers static artwork, so its font software is not bundled or used as an embedded application font.

The font files are loaded locally or embedded from packaged data. No font requests are sent to the Internet. 

## Microsoft Defender protection

Settings → Downloads sets the default for new downloads. Standard scans finished output before publication. Strict stages each archive volume, scans it before extraction, then scans the extracted files. Allow space for both. ZIP selection still limits extraction. A plain file or torrent payload gets one scan. Off skips the optional check. Windows security settings and real-time protection stay under Windows control.

The download form and browser review dialog let you choose a mode or skip the scan for this job. For individual exclusions, submit one link at a time. Automatic captures inherit the global default. Existing unfinished jobs use Standard. Decisions persist through resume. A detection, missing scanner, timeout or error blocks publication. The staged data stays available for retry or removal. Skipping a check on a failed job allows a subsequent resume without that check.

The app invokes the installed MpCmdRun custom scanner with remediation disabled for this request. Findings from that request appear in Kestrel as a failed scan. The scanner can report the same error code for a detection and an operational failure. An archive password can limit inspection of encrypted data until extraction.

## 5.6.2 build candidate

The shared queue and settings retain their existing format. New optional fields store torrent choices and experimental scheduling. Existing jobs keep their original engines. Completion actions are session-only and start disabled.

Browser 5.2.3 retains protocol 1 with optional ownership protocol 2. The shared unpacked path determines the extension ID. Reload after updating. Setup registers the native launcher for Chrome, Edge and Brave. A signed store listing is still required for store onboarding. The extension queues public HTTP GET links. Use Browser only for authenticated or non-replayable downloads. Pending ownership survives worker restarts. Removed handoffs retain a decline receipt, and cancellation rechecks ownership. Use Retry pending handoffs if a transfer remains paused.

