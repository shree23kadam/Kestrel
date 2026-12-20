# Kestrel 4.0.17 comparison

## Download only

| File | Adapters selected | Version | Time (s) | MB/s | CPU | CPU seconds | RAM mean / peak (MiB) | Wi-Fi MB | USB MB | Transfer method | SHA-256 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Drive | Wi-Fi | 1.0.0 | 26.86 | 4.30 | 0.68% | 2.19 | 30.5 / 30.6 | 115.43 | 0.00 | Single stream | Match |
| Drive | Wi-Fi | 4.0.16 | 27.28 | 4.23 | 2.73% | 8.92 | 159.1 / 264.5 | 115.43 | 0.00 | Parallel ranges | Match |
| Drive | Wi-Fi | 4.0.17 | 26.78 | 4.31 | 0.98% | 3.14 | 34.0 / 34.6 | 115.43 | 0.00 | Single stream (adaptive) | Match |
| Drive | Both | 1.0.0 | 25.88 | 4.46 | 0.77% | 2.39 | 30.5 / 30.5 | 115.43 | 0.00 | Single stream | Match |
| Drive | Both | 4.0.16 | 32.03 | 3.60 | 2.57% | 9.86 | 183.2 / 248.4 | 62.47 | 52.95 | Parallel ranges | Match |
| Drive | Both | 4.0.17 | 24.62 | 4.69 | 1.45% | 4.30 | 43.6 / 119.8 | 92.88 | 22.54 | Parallel ranges (adaptive) | Match |
| 1 GB ZIP | Wi-Fi | 1.0.0 | 188.00 | 5.52 | 0.83% | 18.64 | 36.8 / 41.4 | 1038.41 | 0.00 | Parallel ranges | Match |
| 1 GB ZIP | Wi-Fi | 4.0.16 | 220.44 | 4.71 | 2.78% | 73.50 | 274.0 / 554.1 | 1050.53 | 0.00 | Parallel ranges | Match |
| 1 GB ZIP | Wi-Fi | 4.0.17 | 178.81 | 5.81 | 3.24% | 69.50 | 269.4 / 549.5 | 1038.41 | 0.00 | Parallel ranges | Match |
| 1 GB ZIP | Both | 1.0.0 | 99.95 | 10.39 | 1.16% | 13.92 | 43.7 / 55.7 | 387.97 | 650.44 | Parallel ranges | Match |
| 1 GB ZIP | Both | 4.0.16 | 86.36 | 12.02 | 4.25% | 44.03 | 400.2 / 613.8 | 455.93 | 583.01 | Parallel ranges | Match |
| 1 GB ZIP | Both | 4.0.17 | 78.09 | 13.30 | 4.71% | 44.12 | 356.2 / 589.2 | 346.03 | 692.38 | Parallel ranges | Match |

## Extraction from local disk

| File | Source run | Version | Time (s) | Expanded MB/s | CPU | CPU seconds | RAM mean / peak (MiB) | Integrity |
|---|---|---|---:|---:|---:|---:|---:|---|
| Drive | Wi-Fi | 1.0.0 | 2.20 | 54.60 | 7.09% | 1.88 | 33.6 / 34.6 | CRC pass |
| Drive | Wi-Fi | 4.0.16 | 1.53 | 78.57 | 13.44% | 2.47 | 30.9 / 33.1 | CRC pass |
| Drive | Wi-Fi | 4.0.17 | 1.58 | 76.23 | 11.14% | 2.11 | 30.2 / 32.4 | CRC pass |
| Drive | Both | 1.0.0 | 2.19 | 54.98 | 6.84% | 1.80 | 33.7 / 34.3 | CRC pass |
| Drive | Both | 4.0.16 | 1.45 | 82.79 | 11.38% | 1.98 | 31.3 / 36.1 | CRC pass |
| Drive | Both | 4.0.17 | 1.34 | 89.50 | 13.95% | 2.25 | 30.2 / 31.5 | CRC pass |
| 1 GB ZIP | Wi-Fi | 1.0.0 | 26.91 | 90.83 | 4.49% | 14.50 | 38.0 / 39.0 | CRC pass |
| 1 GB ZIP | Wi-Fi | 4.0.16 | 34.56 | 70.71 | 4.69% | 19.45 | 48.5 / 118.5 | CRC pass |
| 1 GB ZIP | Wi-Fi | 4.0.17 | 26.52 | 92.16 | 6.25% | 19.88 | 45.7 / 121.0 | CRC pass |
| 1 GB ZIP | Both | 1.0.0 | 62.66 | 39.00 | 2.19% | 16.50 | 38.8 / 39.4 | CRC pass |
| 1 GB ZIP | Both | 4.0.16 | 32.34 | 75.56 | 4.67% | 18.12 | 50.6 / 121.6 | CRC pass |
| 1 GB ZIP | Both | 4.0.17 | 50.70 | 48.20 | 3.07% | 18.67 | 42.7 / 121.2 | CRC pass |

## Files and methodology

- [Android Studio ZIP](https://dl.google.com/android/studio/ide-zips/2022.2.1.20/android-studio-2022.2.1.20-windows.zip), 1,038,409,667 bytes, 2,515 files, 2,443,753,130 expanded bytes. Reference SHA-256 `cf49d222dbdbf081c9f471a0084bacf15154391cd69985196b2c5f0975f2b29d`.
- [Google Drive ZIP](https://drive.google.com/file/d/1XidNj35sUuDestW39iOyiXk6P03ReQqs/view), 115,425,797 bytes, 1,944 files, 120,293,408 expanded bytes. Reference SHA-256 `c652ff2c6afd6ab6059e2c88cc715c6188814fb75896f959160ebb5b42872dd7`. Reference hashes establish consistency with previous downloads. Publisher authentication was outside the test.

Each condition was measured once, sequentially, on the same Windows computer. Both selects Wi-Fi and Ethernet 2 (USB tethering). The same engine settings as the 4.0.16 comparison were used. Kestrel 4 used Max and automatic HTTP protocol selection. 1.0.0 used its original engine. CPU is average utilization across all twelve logical CPUs and includes child processes. RAM is sampled working set every 150 ms. Timers use isolated engine processes, without the desktop UI. Extraction used the local ZIP; the adapter label identifies the source run. External SHA-256 and full extracted file list, length and CRC-32 comparisons ran outside the timers. All twelve archives and 26,754 extracted file checks passed.

Build and packaging overlapped part of 1.0.0’s Wi-Fi 1 GB ZIP run. Network speeds, disk activity and filesystem caching can fluctuate. The results are observations from individual runs.

## Drive changes

4.0.16 immediately created parallel workers for Drive ZIPs with a Last-Modified validator and range support. 4.0.17 tries a continuous validated response, samples it after 8 MiB or 4 seconds, retains it above 3.5 MiB/s, and hands its existing prefix to the range scheduler if it falls below the threshold. It skips persistent range checkpoints for these date-validated downloads, which restart across interrupted jobs. ZIP integrity validation and extension preservation remain enabled. A sufficiently fast initial stream can stay on Wi-Fi even with Ethernet selected. The threshold is a heuristic, and does not estimate aggregate throughput of a second link when the initial stream is already fast.
