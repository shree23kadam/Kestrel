# Kestrel 3.0.0

[Source code](versions/v3.0.0/) | [Build and test](BUILDING.md) | [MIT license](LICENSE) | [Third-party notices](THIRD_PARTY.md)

[**Windows x64 installer**](https://github.com/shree23kadam/TwinPort/releases/download/v3.0.0/Kestrel-Setup-3.0.0.exe) | [Standalone EXE](https://github.com/shree23kadam/TwinPort/releases/download/v3.0.0/Kestrel-3.0.0.exe) | [Browser extension](https://github.com/shree23kadam/TwinPort/releases/download/v3.0.0/Send-to-Kestrel-3.0.0.zip) | [All releases](https://github.com/shree23kadam/TwinPort/releases) | [Changelog](CHANGELOG.md)

Kestrel downloads parts of one file over multiple network adapters and puts the bytes back in order. It can extract supported ZIP and TAR archives as they arrive.

TwinPort is now **Kestrel**. Version 3.0.0 adds a Windows installer for your account, Start menu shortcuts and an optional desktop shortcut.

**Upgrading from TwinPort?** Finish pending jobs in the old app. Kestrel starts with a separate queue and settings. Reapply mobile data limits before downloading.

Choose **Kestrel-Setup-3.0.0.exe** for installation or **Kestrel-3.0.0.exe** for standalone use. Both include Python and require Microsoft Edge WebView2 Runtime. The builds are unsigned. Check SHA256SUMS.txt before running. The installer includes the extension files.

## Send to Kestrel for Brave, Chrome and Edge

1. Open **Browser extension folder** from Kestrel's Start menu shortcuts. For standalone use, extract **Send-to-Kestrel-3.0.0.zip** to a permanent location.
2. Open the browser's Extensions page, enable **Developer mode**, choose **Load unpacked** and select the **Browser** folder containing manifest.json. Keep that folder in place.
3. With Kestrel running, right-click a direct download link and choose **Send link to Kestrel**. Review the URL in the app before downloading.

Automatic prompts are off by default. Click the extension icon to opt in and grant the optional downloads permission. Browser cookies stay in the browser. Remove the extension separately before uninstalling Kestrel.

Keep the license files with the executable when sharing. Includes unmodified [7-Zip 26.06 by Igor Pavlov](https://github.com/ip7z/7zip/releases/tag/26.06).

## First download

1. Download the **.exe** release asset. Python is bundled. Kestrel requires the Microsoft Edge WebView2 Runtime. The builds are unsigned. See the checksum instructions below.
2. Connect your laptop to Wi-Fi or Ethernet. For an independent second connection, enable USB tethering on a phone using cellular data. Windows may call it Ethernet.
3. Open Kestrel, choose **New download** and paste a direct HTTPS file link. Pick an existing folder and choose the output mode.
4. Select each adapter you want to use. Only the first is selected initially. Set a MiB budget for mobile data if needed.
5. Start the download and check the byte counters. Pause one adapter to keep the others working, or pause the entire job. Find the final path in **History**. Existing names get numbered copies like `Atlas (1).zip`.

## Choosing a mode

| Output | What Kestrel saves | After an interruption |
| --- | --- | --- |
| File | One file. Add the publisher's SHA-256 for verification. | Verified ranges can resume. Single streams restart. |
| ZIP | A folder of unencrypted Stored, Deflate or Zstandard entries. | Completed entries pass a CRC check before reuse. Partial entries restart. |
| TAR | Regular files and directories from TAR, gzip, bzip2 or xz archives. | Extraction restarts. Links and special entries are unsupported. |

Parallel file downloads require byte ranges and either a strong ETag or an expected SHA-256. Otherwise Kestrel can fall back to a single stream. Both streaming modes require byte ranges. Use trusted archives and allow enough space for the **expanded contents**. Kestrel stages the output without saving a second full archive.

**Advanced mode** downloads all volumes before extracting, so allow space for the archive and expanded files. Supply the first URL followed by the remaining parts in order. A supplied SHA-256 covers the first volume. For password-protected downloads enter the password in the advanced settings. For local archives use [Strata](https://github.com/shree23kadam/Strata).

## Getting the best speed

Wi-Fi and Ethernet on one router usually share an internet connection. Kestrel groups adapters with matching gateways and adjusts requests as speeds change. In [21 earlier TwinPort trials](BENCHMARKS.md), Ethernet plus cellular averaged **103.93 Mbps**, ahead of all three adapters at **99.04 Mbps**. Your results will depend on the network and server.

- **Mobile data** — Budgets count job payload including retries. Adapter allowances count HTTP payload across jobs. Protocol overhead, other apps and previous versions are excluded. Leave a margin for carrier usage.
- **Recovery** — Choose **Save for later** and keep the hidden staging folder. Finish jobs in the version that started them. Each version uses a separate queue.
- **Scheduling** — Keep Windows awake and Kestrel running. You can hide it in the tray.

## Check the executable

In PowerShell, from the download folder, run

~~~powershell
Get-FileHash .\Kestrel-Setup-3.0.0.exe -Algorithm SHA256
~~~

Compare the full hash with [SHA256SUMS.txt](SHA256SUMS.txt) or the release checksum. A match confirms the file matches the published build.

## Source and contributions

Kestrel is open source under the [MIT license](LICENSE). Download the [complete 3.0.0 source ZIP](https://github.com/shree23kadam/TwinPort/archive/refs/tags/v3.0.0-source.zip) or clone this repository. The original v3.0.0 release tag predates the source publication.

The [source directory](versions/v3.0.0/) contains the Python downloader and desktop app, HTML interface, [C++ planner and C# extraction worker](versions/v3.0.0/Core/), [browser extension](versions/v3.0.0/Browser/), tests, packaging scripts and Windows installer definition. See the [build guide](BUILDING.md) to compile and run the tests.

Pull requests are welcome. Include a regression test for bug fixes and describe the Windows configuration you tested. Keep personal URLs, credentials, download histories and generated builds out of commits. Bundled dependencies retain [their own license terms](THIRD_PARTY.md).

[Report a problem](https://github.com/shree23kadam/TwinPort/issues/new/choose) with the version, mode and steps to reproduce. Remove private URLs, filenames, IP addresses and local paths from screenshots or logs.

