# Kestrel 4.0.15 performance check

19 December 2026 · Windows 11 x64 · 12 logical CPUs · Wi-Fi only, Ethernet disconnected

## Method

Each client downloaded the [Google Android Studio ZIP](https://dl.google.com/android/studio/ide-zips/2022.2.1.20/android-studio-2022.2.1.20-windows.zip) to a fresh directory on the same local drive. The file contains 1,038,409,667 bytes. Expected SHA-256 was `cf49d222dbdbf081c9f471a0084bacf15154391cd69985196b2c5f0975f2b29d`.

One sequential run per client in table order. The result describes these runs only. Variable CDN and Wi-Fi performance can change the ranking. No network settings were changed. Separate temporary Kestrel profiles used the packaged desktop applications, Smart mode, no speed limit and the expected SHA-256. Version 4.0.14 used Standard and 4.0.15 used Automatic. Chrome 158.0.8127.108 ran headless via Playwright with a fresh browser profile. The Kestrel clock starts on the first observed active job and stops at output publication. Chrome timing includes clicking the link and waiting for download completion. This excludes application startup and the independent final SHA-256 pass. The Kestrel downloads include inline hashing.

CPU time and working sets were sampled about every 150 ms for each process tree. CPU percentages use all logical processors. Polling can miss short-lived processes. Summing working sets can count shared pages more than once. RAM figures are mean and sampled peak in MiB. Throughput uses decimal MB/s.

## Downloads

| Client | Seconds | MB/s | CPU seconds | CPU mean | RAM mean / peak |
|---|---:|---:|---:|---:|---:|
| Kestrel 4.0.14 | 263.52 | 3.94 | 54.55 | 1.73% | 522.8 / 616.2 |
| Chrome | 221.17 | 4.70 | 20.20 | 0.76% | 446.1 / 493.0 |
| Kestrel 4.0.15 | 186.34 | 5.57 | 72.08 | 3.22% | 538.8 / 655.0 |

All three downloads matched SHA-256. Both Kestrel jobs recorded 249 requests, zero retries and zero duplicate payload bytes. Automatic finished on HTTP/3 with eight workers. Peak block wait was 1,891 ms and peak checkpoint time was 109 ms. Throughput rose 41.4% over 4.0.14 and 18.7% over Chrome at a cost of 17.53 extra CPU seconds versus 4.0.14.

## Local extraction

Each client’s saved ZIP was extracted to its own empty folder. Chrome has no ZIP extractor, so Windows tar.exe is a separate reference. The Kestrel timings isolate each version’s unpack function under the Python build environment, including the process and measurement harness. Windows figures cover tar.exe. This measures expanded output bytes per second, excluding independent post-extraction verification. Filesystem caches were not flushed. These are separate workloads from live ZIP streaming, with no desktop progress rendering during extraction.

| Extractor | Seconds | Output MB/s | CPU seconds | CPU mean | RAM mean / peak |
|---|---:|---:|---:|---:|---:|
| Kestrel 4.0.14 | 19.06 | 128.20 | 18.42 | 8.05% | 40.5 / 45.7 |
| Windows tar on Chrome copy | 9.81 | 249.06 | 9.23 | 7.84% | 13.3 / 13.5 |
| Kestrel 4.0.15 | 15.78 | 154.85 | 18.53 | 9.79% | 48.5 / 79.0 |

All three extracted file sets matched names, sizes and CRC-32 for 2,515 files totalling 2,443,753,130 bytes. Extraction throughput rose 20.8%. Adding the separate timings gives 282.58 s for 4.0.14, 230.98 s for Chrome plus Windows tar and 202.12 s for 4.0.15.

## Implementation and coverage

* Automatic tests useful ranges over the available transports. Large Smart and Max jobs can change their worker count using unique bytes per second. The feedback history is process-local. Single-worker trials still use ranges on eligible resources.
* Response headers are checked before releasing complete 512 KiB blocks. The final block waits for response completion. Standard can reuse the probe connection. Native requests can share an adapter-specific curl multi handle per protocol.
* Added single-adapter rescue for stalled work, throttling delays and bounded endpoint revalidation. The desktop shows the transfer path and protocol alongside worker information. Diagnostics and durable checkpoint work run on background threads. The writer limits read-ahead on stalls.
* Independent eligible deflated entries can decode in parallel. The reader keeps stored files, larger entries and rate-limited jobs streaming. Existing CPU affinity pools remain in use. The shared profile requires no migration.
* All 98 packaged tests passed, including live adapter switching and corrupt ZIP handling. WebView2 startup, settings, controls and history charts passed. Separate pooled HTTP/2 and HTTP/3 samples each matched the first 524,288 bytes of the baseline ZIP.
* Limits of this build include no automatic competition against a whole-file continuous GET on range-capable hosts, no reuse of a range-ignored 200 probe body, no full DNS/TLS stage tracing or cross-job host throttling. The pool uses direct callbacks with bounded read-ahead. A paused callback can stall other streams on that pool. No new random-offset disk writer was introduced.
* No physical dual-adapter transfer, repeated randomized run series, additional internet origins or full internet streaming-extraction benchmark were performed. The installer was compiled separately. The test used a disposable installed file layout without registering an installation or changing user startup settings.

## Build verification

Kestrel 4.0.14 executable SHA-256 was unchanged at `0A79921CF195CB181EF6E93CF0C7735ED28BB7665677AC54A52AE2B76FD223C4`.

* EXE SHA-256 `894EAA19394D74E41461FFA513C79FC40DCE60F5F6F0B85892FF406EBDD3925E`
* Setup SHA-256 `A934C879E6D273C0D452E478AEC87D76E7229081DC5E8003BCEBD0F3FBFCB762`

