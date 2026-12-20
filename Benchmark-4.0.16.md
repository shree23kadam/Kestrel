# Kestrel 4.0.16 vs 4.0.15

Windows / one run per combination / 4.0.15 first, then 4.0.16

## Timing and resource usage

Throughput uses decimal MB per second. Download uses file size. Extraction uses expanded size. CPU is average percentage of all 12 logical processors. RAM shows mean / peak working set in MiB. Adapter columns are reported traffic in MB and may include probes and retries.

Drive improved from 111.08 to 26.62 seconds with both links. 4.0.15 used only Wi-Fi on that file and dropped the extension. 4.0.16 used both links and saved .zip in both Drive runs. Studio was fastest on Wi-Fi alone. Extraction results varied, with the Studio Wi-Fi run 18.8% slower by throughput. Peak download memory reached 620 MiB.

## Download only

| File | Selected | Version | Seconds | MB/s | Change | CPU | CPU s | RAM MiB | Wi-Fi MB | USB MB | Saved suffix |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Studio | Wi-Fi | 4.0.15 | 244.91 | 4.24 | - | 2.36% | 69.45 | 119.2 / 191.7 | 1042.20 | 0.00 | .zip |
| Studio | Wi-Fi | 4.0.16 | 202.66 | 5.12 | +20.8% | 3.04% | 74.00 | 298.5 / 507.1 | 1040.04 | 0.00 | .zip |
| Studio | Both | 4.0.15 | 321.14 | 3.23 | - | 1.90% | 73.34 | 135.1 / 262.0 | 556.06 | 482.87 | .zip |
| Studio | Both | 4.0.16 | 286.27 | 3.63 | +12.2% | 2.44% | 83.92 | 416.2 / 619.9 | 741.87 | 296.54 | .zip |
| Drive | Wi-Fi | 4.0.15 | 110.78 | 1.04 | - | 0.66% | 8.78 | 33.8 / 33.8 | 115.43 | 0.00 | none |
| Drive | Wi-Fi | 4.0.16 | 34.41 | 3.35 | +222.0% | 2.30% | 9.48 | 166.2 / 258.9 | 118.05 | 0.00 | .zip |
| Drive | Both | 4.0.15 | 111.08 | 1.04 | - | 0.83% | 11.02 | 33.9 / 34.0 | 115.43 | 0.00 | none |
| Drive | Both | 4.0.16 | 26.62 | 4.34 | +317.2% | 2.96% | 9.47 | 173.1 / 238.7 | 66.14 | 49.28 | .zip |

## Extract from disk

| File | Selected | Version | Seconds | MB/s | Change | CPU | CPU s | RAM MiB |
|---|---|---|---|---|---|---|---|---|
| Studio | Wi-Fi | 4.0.15 | 165.44 | 14.77 | - | 1.60% | 31.69 | 40.9 / 79.1 |
| Studio | Wi-Fi | 4.0.16 | 203.86 | 11.99 | -18.8% | 1.36% | 33.16 | 43.2 / 121.7 |
| Studio | Both | 4.0.15 | 202.17 | 12.09 | - | 1.25% | 30.44 | 43.1 / 78.5 |
| Studio | Both | 4.0.16 | 178.26 | 13.71 | +13.4% | 1.40% | 29.95 | 41.6 / 123.0 |
| Drive | Wi-Fi | 4.0.15 | 11.58 | 10.39 | - | 1.99% | 2.77 | 31.0 / 35.2 |
| Drive | Wi-Fi | 4.0.16 | 3.72 | 32.35 | +211.4% | 6.79% | 3.03 | 30.9 / 32.2 |
| Drive | Both | 4.0.15 | 4.73 | 25.41 | - | 5.56% | 3.16 | 30.8 / 33.5 |
| Drive | Both | 4.0.16 | 2.91 | 41.39 | +62.9% | 8.11% | 2.83 | 30.8 / 32.0 |

## Integrity

* [Android Studio 2022.2.1.20 Windows ZIP](https://dl.google.com/android/studio/ide-zips/2022.2.1.20/android-studio-2022.2.1.20-windows.zip) contained 1,038,409,667 bytes. All four copies matched the previous benchmark SHA-256 `cf49d222dbdbf081c9f471a0084bacf15154391cd69985196b2c5f0975f2b29d`. All 2,515 files per run matched, totaling 2,443,753,130 expanded bytes.
* [LAION deduplication test set](https://github.com/LAION-AI/image-deduplication-testset) on [Google Drive](https://drive.google.com/file/d/1XidNj35sUuDestW39iOyiXk6P03ReQqs/view) contained 115,425,797 bytes. All four copies matched SHA-256 `c652ff2c6afd6ab6059e2c88cc715c6188814fb75896f959160ebb5b42872dd7`. The first 4.0.15 download supplied the reference. Matching hashes show consistency across runs. Publisher authenticity remains unverified. All 1,944 files per run matched, totaling 120,293,408 expanded bytes.

## Method and limits

* Each version ran its Python Manager engine in an isolated profile with Max selected, automatic protocol selection, no speed limit, no supplied checksum and download only. Both means Wi-Fi and Ethernet 2 (USB tethering) were selected. Windows network settings stayed unchanged. The direct Drive download used a public file without account credentials.
* Timing began as the job left the queue and ended at completion, including internal verification. A separate SHA-256 check followed. After recording its suffix, each archive was renamed locally for a separate Smart extraction in a fresh process. The harness then checked the complete set of output paths, lengths and CRC-32 values against the ZIP directory. The network labels on extraction identify the input run only.
* Sampling every 150 ms included process descendants, excluding desktop UI. Brief peaks may be missed. Changes compare throughput against 4.0.15 in the same condition. Single sequential observations with variable server load, caching, disk activity and build/test activity during parts of the baseline cannot establish a typical speedup.
* The internet runs used adaptive concurrency. A ceiling of 32 simultaneous range requests does not imply 32 independent TCP connections. HTTP/2 and HTTP/3 can multiplex requests. The experimental offset writer stayed off. Authenticated Drive metadata retrieval was outside this test.

## Controlled request scaling

Local HTTP server with a 64 MiB file and each response paced at 4 MiB/s. Peak counts are concurrent server handlers. This demonstrates request concurrency under a per-stream limit. Internet speeds depend on the origin and network.

| Max requests | Peak | Seconds | MB/s | SHA-256 |
|---|---|---|---|---|
| 1 | 1 | 16.046 | 4.18 | OK |
| 2 | 2 | 8.063 | 8.32 | OK |
| 4 | 4 | 4.031 | 16.65 | OK |
| 8 | 8 | 2.094 | 32.05 | OK |
| 12 | 12 | 2.031 | 33.04 | OK |
| 16 | 16 | 1.156 | 58.05 | OK |
| 32 | 32 | 0.797 | 84.2 | OK |

## Remaining work

The original speed plan also proposed counting open sockets, dedicated tests of each adapter's incremental benefit, more detailed disk queue measurements, a native full-body transport comparison and staged versus streaming extraction tests. These remain open. Repeated, interleaved runs are needed before changing defaults based on this benchmark.
