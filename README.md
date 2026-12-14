# TwinPort

**One download across multiple connections.** TwinPort splits a file into ranges, fetches them over selected Windows network adapters and puts the bytes back in order. For ZIP and TAR downloads, it can write the extracted files directly to a folder.

[**Download TwinPort 2.6.0 · Windows x64**](https://github.com/shree23kadam/TwinPort/releases/download/v2.6.0/TwinPort-2.6.0.exe) · [All releases](https://github.com/shree23kadam/TwinPort/releases) · [What's new](CHANGELOG.md) · [Speed tests](BENCHMARKS.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/dark.png">
  <img src="assets/light.png" alt="TwinPort extracting a ZIP across Ethernet, Wi-Fi and USB tethering with live speed and individual pause controls">
</picture>

*TwinPort 2.1.0 with simulated transfer data. [Dark view](assets/dark.png) · [Light view](assets/light.png)*

**Upgrading from an older version?** Finish existing transfers there. The new profile starts empty. Reapply adapter speed limits and data allowances in **Settings → Manage adapters**.

## First download

1. Download the **.exe** release asset. Python is bundled. Version 2 requires the Microsoft Edge WebView2 Runtime. The builds are unsigned. See the checksum instructions below.
2. Connect your laptop to Wi-Fi or Ethernet. For an independent second connection, enable USB tethering on a phone using cellular data. Windows may call it Ethernet.
3. Open TwinPort, choose **New download** and paste a direct HTTPS file link. Pick an existing folder and choose the output mode.
4. Select each adapter you want to use. Only the first is selected initially. Set a MiB budget for mobile data if needed.
5. Start the download and check the byte counters. Pause one adapter to keep the others working, or pause the entire job. Find the final path in **History**. Existing names get numbered copies like `Atlas (1).zip`.

## Choosing a mode

| Output | What TwinPort saves | After an interruption |
| --- | --- | --- |
| File | One file. Add the publisher's SHA-256 for verification. | Verified ranges can resume. Single streams restart. |
| ZIP | A folder of unencrypted Stored, Deflate or Zstandard entries. | Completed entries pass a CRC check before reuse. Partial entries restart. |
| TAR | Regular files and directories from TAR, gzip, bzip2 or xz archives. | Extraction restarts. Links and special entries are unsupported. |

Parallel file downloads require byte ranges and either a strong ETag or an expected SHA-256. Otherwise TwinPort can fall back to a single stream. Both streaming modes require byte ranges. Use trusted archives and allow enough space for the **expanded contents**. TwinPort stages the output without saving a second full archive.

**Advanced mode** downloads all volumes before extracting, so allow space for the archive and expanded files. Supply the first URL followed by the remaining parts in order. A supplied SHA-256 covers the first volume. For password-protected downloads enter the password in the advanced settings. For local archives use [Strata](https://github.com/shree23kadam/Strata).

## Getting the best speed

Wi-Fi and Ethernet on one router usually share an internet connection. TwinPort groups adapters with matching gateways and adjusts requests as speeds change. In [21 short trials](BENCHMARKS.md), Ethernet plus cellular averaged **103.93 Mbps**, ahead of all three adapters at **99.04 Mbps**. Your results will depend on the network and server.

- **Mobile data** — Budgets count job payload including retries. Adapter allowances count HTTP payload across jobs. Protocol overhead, other apps and previous versions are excluded. Leave a margin for carrier usage.
- **Recovery** — Choose **Save for later** and keep the hidden staging folder. Finish jobs in the version that started them. Each version uses a separate queue.
- **Scheduling** — Keep Windows awake and TwinPort running. You can hide it in the tray.
- **Chrome and Edge** — In Settings, open the extension folder. Enable Developer mode in the browser's extensions manager, choose **Load unpacked** and select the Browser folder. Right-click a direct link to send it to the running app. Browser cookies stay in the browser.

## Check the executable

In PowerShell, from the download folder, run

~~~powershell
Get-FileHash .\TwinPort-2.6.0.exe -Algorithm SHA256
~~~

Compare the full hash with [SHA256SUMS.txt](SHA256SUMS.txt) or the release checksum. A match confirms the file matches the published build. The app is closed source. GitHub's automatic source archives contain this documentation and its assets.

[Report a problem](https://github.com/shree23kadam/TwinPort/issues/new/choose) with the version, mode and steps to reproduce. Remove private URLs, filenames, IP addresses and local paths from screenshots or logs.

