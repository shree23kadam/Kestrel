# Kestrel 5.6.3

[Source code](versions/v5.6.3/) | [Build and test](BUILDING.md) | [MIT license](LICENSE) | [Third-party notices](THIRD_PARTY.md)

[**Windows x64 installer**](https://github.com/shree23kadam/Kestrel/releases/download/v5.6.3/Kestrel-Setup-5.6.3.exe) | [Standalone EXE](https://github.com/shree23kadam/Kestrel/releases/download/v5.6.3/Kestrel-5.6.3.exe) | [Browser extension](https://github.com/shree23kadam/Kestrel/releases/download/v5.6.3/Send-to-Kestrel-5.2.3.zip) | [All releases](https://github.com/shree23kadam/Kestrel/releases) | [Changelog](CHANGELOG.md)

Kestrel downloads parts of one file over multiple network adapters and puts the bytes back in order. It can extract supported ZIP and TAR archives as they arrive.

The Windows installer sets up Start menu shortcuts and an optional desktop shortcut.

## New in 5.6.3

- Added explicit output modes: **Auto detect** (extract supported archives, otherwise save file), **Download only** (save the original file as-is), **Advanced archive** (ZIP / 7z / RAR / multipart/password), plus explicit ZIP/TAR extract modes.
- Fixed ZIP downloads being forced through extraction when you wanted the original file: **Download only** saves the archive/file without unpacking.
- Fixed 7z/RAR handling: 7z/RAR/multipart/compressed archives are routed to the staged download-then-extract path (7z worker) instead of the ZIP/TAR stream-extract path. (True streaming 7z extraction is not claimed.)
- Browser extension remains 5.2.3 (unchanged identity/contract).

## New in 5.6.2

Brave/Chromium browser-capture fix: origin gate accepts registered native-host allowed origins (fixes stale direct-origin pairing blocking Brave). Stale handoff self-heal, one-click "Fix stuck handoffs", auto-permission request, and setup_extension.ps1 repair flow. Extension 5.2.3.

## New in 5.6.1

Removed browser handoffs now retain a durable decline receipt, with ownership checked again before browser cancellation. Paired-origin validation and shortcut compatibility are improved. Extension 5.2.2 handles missing downloads permission and removes dormant click interception. Includes defensive torrent reconfiguration and thread-start failure fixes.

Torrent multi-interface binding remains experimental; aggregation and the public-torrent benchmark are unverified. Store distribution and authenticated request replay remain pending. See [verification](VERIFICATION-5.6.1.md).

## Microsoft Defender protection

- Standard scans finished output before Kestrel moves it into place. This is the default.
- Strict stages and scans complete archives before extraction, then scans the extracted files. Allow disk space for both.
- Off skips Kestrel’s optional scan. Choose a one-time exclusion on the download form or in browser review. Windows security settings stay under your control.
- A detection or scan error blocks publication and allows retry. Defender must be available for protected jobs.

The new navy, teal and gold interface uses a shared outlined wordmark in the desktop app and browser extension. Automatic output preserves filenames for ordinary files. Existing 4.x queues and preferences carry over. Quit earlier builds before installing. Windows x64 builds are unsigned.

## Updates and browser integration

Use the same shared unpacked extension in Brave, Chrome or Edge across desktop releases. Its version is independent of Kestrel; app-only updates leave its files and preferences intact. The extension popup displays the running desktop version. Reload the extension once when its own code changes.

See the [release policy](RELEASE_POLICY.md) for Semantic Versioning, direct upgrades and browser compatibility.

## Updates and connection access

Use Check for updates above the sidebar version number to install the latest stable release from GitHub after installer verification. Redirects are resolved independently over each selected connection. A server may restrict a signed link to a single IP address; Kestrel continues over authorized connections.

## History management

Select individual History entries or use Select all, then choose Remove selected to remove them together. Existing downloaded files and extracted folders are preserved.

## Highlights

- **Adaptive Drive downloads.** Measure a continuous stream first and expand to parallel ranges when needed, preserving the downloaded bytes.

- **Adaptive range requests.** Choose a ceiling of up to 32 simultaneous requests for eligible downloads. The redesigned dashboard shows adapter activity and download speed.

- **Automatic transport selection.** Compare HTTP protocols on large HTTPS jobs. See the [download and extraction benchmark](Benchmark-4.0.17.md).

- **Choose your networks.** Add or remove adapters during supported file and ZIP transfers. Set speed limits and mobile data allowances.
- **Save disk space.** Select folders inside a ZIP and extract while downloading. Atlas.2.zip becomes Atlas.2, with numbered copies when needed.
- **Stay in your browser.** Use compact confirmation and completion windows or start automatically with your saved settings.

**Upgrading** — Quit the older app first. 5.6.1 shares the 4.0.x profile. Existing shared browser installations keep their identity and preferences; reload the unpacked extension once for 5.2.2.

Choose **Kestrel-Setup-5.6.1.exe** for installation or **Kestrel-5.6.1.exe** for standalone use. Both include Python and require Microsoft Edge WebView2 Runtime. The builds are unsigned. Check SHA256SUMS.txt before running. The installer includes the extension files.

## Send to Kestrel for Brave, Chrome and Edge

1. Open **Browser extension folder** from Kestrel's Start menu shortcuts. For standalone use, extract **Send-to-Kestrel-5.2.2.zip** to a permanent location.
2. Open the browser's Extensions page, enable **Developer mode**, choose **Load unpacked** and select the **Browser** folder containing manifest.json. Keep that folder in place.
3. Pair the extension with Kestrel. For automatic capture, allow HTTP and HTTPS site access, choose **Kestrel only**, set the minimum to **0** and refresh existing tabs.

Eligible HTTP/HTTPS downloads pause until the desktop acknowledges durable ownership, then the browser copy is cancelled. Offline or declined handoffs resume browser handling. Cookies, authorization, referrer and POST-body replay are unsupported; use browser handling for these downloads. Remove the extension separately when uninstalling.

Keep the license files with the executable when sharing. Includes unmodified [7-Zip 26.06 by Igor Pavlov](https://github.com/ip7z/7zip/releases/tag/26.06).

## First download

1. Download the **.exe** release asset. Python is bundled. Kestrel requires the Microsoft Edge WebView2 Runtime. The builds are unsigned. See the checksum instructions below.
2. Connect your laptop to Wi-Fi or Ethernet. For an independent second connection, enable USB tethering on a phone using cellular data. Windows may call it Ethernet.
3. Open Kestrel, choose **New download** and paste a direct HTTPS file link. Pick an existing folder and choose the output mode.
4. Select each adapter you want to use. Set a MiB budget for mobile data if needed.
5. Start the download and check the byte counters. Pause one adapter to keep the others working, or pause the entire job. Find the final path in **History**. Existing names get numbered copies like `Atlas (1).zip`.

## Choosing a mode

| Output | What Kestrel saves | After an interruption |
| --- | --- | --- |
| File | One file. Add the publisher's SHA-256 for verification. | Verified ranges can resume. Single streams restart. |
| ZIP | A folder of unencrypted Stored, Deflate or Zstandard entries. | Completed entries pass a CRC check before reuse. Partial entries restart. |
| TAR | Regular files and directories from TAR, gzip, bzip2 or xz archives. | Extraction restarts. Links and special entries are unsupported. |

Parallel file downloads require byte ranges and either a strong ETag or an expected SHA-256. Otherwise Kestrel can fall back to a single stream. Both streaming modes require byte ranges. Use trusted archives and allow enough space for the **expanded contents**. If a server lacks range support, Kestrel can download the complete ZIP or TAR before extraction. Allow space for the archive as well.

**Advanced mode** downloads all volumes before extracting, so allow space for the archive and expanded files. Supply the first URL followed by the remaining parts in order. A supplied SHA-256 covers the first volume. For password-protected downloads enter the password in the advanced settings. For local archives use [Strata](https://github.com/shree23kadam/Strata).

## Getting the best speed

Wi-Fi and Ethernet on one router usually share an internet connection. Kestrel groups adapters with matching gateways and adjusts requests as speeds change. In [21 earlier trials](BENCHMARKS.md), Ethernet plus cellular averaged **103.93 Mbps**, ahead of all three adapters at **99.04 Mbps**. Your results will depend on the network and server.

- **Mobile data** — Budgets count job payload including retries. Adapter allowances count HTTP payload across jobs. Protocol overhead, other apps and previous versions are excluded. Leave a margin for carrier usage.
- **Recovery** — Choose **Save for later** and keep the hidden staging folder. Finish jobs in the version that started them. 
- **Scheduling** — Keep Windows awake and Kestrel running. You can hide it in the tray.

## Check the executable

In PowerShell, from the download folder, run

~~~powershell
Get-FileHash .\Kestrel-Setup-5.6.1.exe -Algorithm SHA256
~~~

Compare the full hash with [SHA256SUMS.txt](SHA256SUMS.txt) or the release checksum. A match confirms the file matches the published build.

## Source and contributions

Kestrel is open source under the [MIT license](LICENSE). Download the [complete 5.6.1 source ZIP](https://github.com/shree23kadam/Kestrel/releases/download/v5.6.1/Kestrel-5.6.1-source.zip) or clone this repository.

The [source directory](versions/v5.6.1/) contains the Python downloader and desktop app, HTML interface, [C++ planner and C# extraction worker](versions/v5.6.1/Core/), [browser extension](versions/v5.6.1/Browser/), tests, packaging scripts and Windows installer definition. See the [build guide](BUILDING.md) to compile and run the tests.

Pull requests are welcome. Include a regression test for bug fixes and describe the Windows configuration you tested. Keep personal URLs, credentials, download histories and generated builds out of commits. Bundled dependencies retain [their own license terms](THIRD_PARTY.md).

[Report a problem](https://github.com/shree23kadam/Kestrel/issues/new/choose) with the version, mode and steps to reproduce. Remove private URLs, filenames, IP addresses and local paths from screenshots or logs.
