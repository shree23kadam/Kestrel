# TwinPort 2.3.0 for Windows x64

Double-click **TwinPort-2.3.0.exe**. Python is bundled. The desktop interface uses Microsoft Edge WebView2 Runtime. This build is unsigned. The original TwinPort can finish an existing transfer independently. New jobs and history stay separate.

Uses a separate profile. Saved jobs stay with their previous versions unless copied explicitly. Includes backports.zstd and Zstandard. See LICENSE.txt and LICENSE_zstd.txt.

## Advanced extraction
Select Advanced to download first, then extract. This uses temporary archive space. Enter a direct URL for the first volume and the remaining URLs in sequence. Supported names include .part01.rar, .rar with .r00 and .7z.001. A supplied SHA-256 applies to the first volume. Every volume digest is recorded in the report. Use the password field under Speed, schedule and verification. Passwords are kept in process memory. After reopening, use Update link / password before resuming. ZIP now streams Zstandard as well. Advanced jobs check format checksums when available, limit parallel ZIP work by available CPU and memory and use one lane on rotating or unidentified drives. Stopping during extraction retains downloaded parts and restarts local extraction on resume.

Includes unmodified 7-Zip 26.06 by Igor Pavlov. See 7-Zip-License.txt and https://github.com/ip7z/7zip/releases/tag/26.06 for license and corresponding source.

## Adaptive scheduling

This release keeps a separate profile from 2.2.1. Finish pending jobs in the version that started them. Reload the 2.3.0 extension for its separate loopback port 49330.

For parallel downloads, adapters with the same IPv4 gateway share four request slots per job (at least one each if more than four are present). Each independent route ramps from two to four. After three successful measurements per connection the shared pool weights slots by smoothed per-stream throughput. Faster workers pull new blocks immediately. A paused adapter releases its allocation as requests finish. The gateway match is a heuristic. Different routers can use the same gateway address.

The scheduler adjusts request sizes in powers of two from 512 KiB to 4 MiB with separate growth and shrink thresholds. When few queued blocks remain it uses short requests. An ordered read blocked by a slow request can ask another uncapped adapter for that block after 1.25–3 seconds without progress. This can increase payload usage. Rate-limited jobs skip these duplicate requests. Speed readings use the last four samples and the graph retains raw sample rates.

## Using multiple connections

1. Connect Wi-Fi and USB tethering. Check that the phone is using cellular data. Windows may call the phone connection Ethernet.
2. Add a download, paste a direct HTTP or HTTPS link, and select an existing folder. Existing files and folders are preserved. TwinPort adds (1), (2), and so on to the new copy when it finishes. The final path appears in History. Version 2.3.0 uses a separate queue from 2.0.0.
3. Select both adapters. Only the first is checked by default. For metered traffic, enter a budget in MiB beside the adapter. Blank or zero means unlimited. Leave room for overhead. The budget measures job payload, including probes and downloaded retries, and excludes protocol overhead and other apps. A crash can lose recent accounting. It is not a carrier billing limit.
4. Choose a combined speed limit per job or leave it unlimited. A future start time uses the computer's local clock. Keep TwinPort running and Windows awake. You can hide the window in the tray.
5. Check the connection counters to see which adapters fetched bytes. The scheduler adjusts request sizes and worker counts per adapter. Two routes may share a bottleneck. Speeds depend on the server, signal, disk, and CPU.

## Integrity and recovery

- **File** uses parallel ranges with a strong ETag or an expected SHA-256. Supply the publisher's SHA-256 when available. Otherwise a computed digest is a record of the bytes received. Single-stream transfers restart after interruptions.
- **ZIP** reads the archive directory and extracts unencrypted Stored, Deflate or Zstandard (93 and 20) entries directly to a staging folder. Completed entries are checked by CRC before reuse. A partial entry starts over.
- **TAR** streams regular files and folders from TAR, gzip, bzip2 or xz archives. It restarts extraction after interruption. Links and special entries are unsupported. Use trusted archives. TAR does not provide a checksum for each file's contents.
- Both extraction modes require byte ranges. Free space must cover extracted files. There is no full archive copy. The final name appears only after successful processing.
- Pause a single connection or the whole job. An outstanding read may finish. Already buffered data may still use your connection. **Save for later** stops the job on disk. Resume verifies supported checkpoints. After an unexpected exit, look for saved jobs and click Resume. Leave the hidden .twinport-… staging directory in place. Removing an unfinished job deletes its partial files.
- Temporary connection failures trigger retries. If the phone changes address or a budget runs out, save the job, check the adapter list, edit limits and resume. Use Update link / password for expired links. Reuse requires matching identity. A changed source may require a fresh job.

## Reports and browser integration

**Report** opens a JSON summary. The matching .jsonl contains timestamped samples and request events under %LOCALAPPDATA%\TwinPort\2.3.0. CPU, memory and disk activity are system-wide. Request timing includes setup and time to response headers. Reports can reveal hostnames, local paths and filenames. The queue protects stored URLs with Windows DPAPI under your account. Removing a job also deletes its local reports.

For optional Chrome or Edge integration, use Settings → Open extension folder. In the browser's extensions manager enable Developer mode and select Load unpacked, then choose the Browser folder. With TwinPort open, right-click a direct link and choose Send link to TwinPort. Review the URL before starting. Browser cookies and sessions are not transferred.

## Release checks

The executable supports --self-test for local transfer tests and --smoke for a hidden WebView2 startup check. Results are saved in the profile as self-test.log and smoke.txt. Run checks with this version closed. The build script refuses to replace published releases.

## Controls in 2.3.0

Start with Smart automatic. It uses observed throughput, latency and variability and may idle a slow shared route. Maximum requests up to four workers per adapter. Stability limits concurrency and disables duplicate rescue. Failover uses the first available route. Data saver prefers unlimited routes, then one budgeted route. Custom assigns one to four lanes per selected route. Only selected adapters may rejoin. The monitor polls about every three seconds plus adapter discovery time. A topology change saves and restarts the active transfer with its original limits. A single stream restarts at byte zero.

Auto inspects file signatures. It streams supported tagged ZIP and TAR archives and stages other recognized archives, password jobs, expected SHA-256 jobs and sources without usable ranges or validators. Staging can require space for the archive and all output. Use Advanced for multipart sets. Direct ZIP checks each completed member. Strict integrity requires a strong ETag or a publisher digest. An ETag indicates version consistency and cannot authenticate a publisher. File checkpoints store rolling SHA-256 digests at MiB boundaries, with a flush every 8 MiB and on orderly stops.

Payload includes prior attempts. Unique and repeated bytes describe the current attempt. Checked bytes reflect restored verified file data, matched expected hashes or ZIP member checks. Advanced mode reports archive checks separately. The JSON report keeps the most recent 60 speed samples. Range events contain adapter, start offset, requested bytes, read bytes, overlapping bytes, whether this response completed a block, and elapsed seconds.

Optional Windows settings include clipboard review for this session, Explorer integration for .url shortcuts and shutdown after a successful queue. Disable Explorer integration before moving the EXE. Save work before arming shutdown. Cancel via the countdown banner. No automatic profile migration occurs.
