# TwinPort 2.6.0 transfer tests

These Windows x64 tests used a local HTTP/1.1 range server with a strong ETag and one loopback connection. We compared TwinPort in Smart mode with the [Plexo 1.0.0 transfer engine](https://github.com/anmolkapil/plexo/tree/eff2c2c9d63a736f4413a8e693e02794b861a21e) running in a Node harness. The harness supplied a 1,024-byte probe and simulated Electron callbacks. Timings cover the initial probe through file publication. Desktop UI, application startup and the independent final hash check are excluded.

| Size | TwinPort time | Plexo time | TwinPort CPU seconds | Plexo CPU seconds | TwinPort peak RAM | Plexo peak RAM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 GB | 4.12 s | 10.05 s | 4.67 | 3.55 | 72.6 MiB | 127.8 MiB |
| 5 GB | 91.38 s | 97.59 s | 22.48 | 15.59 | 76.9 MiB | 138.5 MiB |
| 10 GB | 191.15 s | 205.30 s | 46.34 | 29.84 | 80.3 MiB | 128.3 MiB |

Each large file ran once per engine, alternating which engine went first. TwinPort finished sooner and used less peak memory in these runs. Plexo used fewer requests and less CPU time. Across four paired runs per small file, median times for TwinPort and Plexo were 26.5 and 54.3 ms for 1 MB, and 147.4 and 434.4 ms for 32 MB. All 22 outputs matched the reference length and SHA-256 digest.

Local storage and caching affect these timings. They cannot predict internet speeds, mobile data costs or performance across multiple adapters.

# Does a third adapter help?

On this setup, **Ethernet and a cellular USB tether** had the highest average throughput. Wi-Fi and Ethernet shared one home router. Adding both home adapters did little for throughput.

| Connection | Version | Trials | Mean Mbps |
| --- | --- | ---: | ---: |
| Ethernet | 2.1.0 | 3 | 32.14 |
| Wi-Fi | 2.1.0 | 3 | 32.66 |
| Wi-Fi + Ethernet | 2.1.0 | 3 | 31.52 |
| USB tether | 2.1.0 | 2 | 80.22 |
| Ethernet + USB tether | 2.1.0 | 2 | **103.93** |
| Wi-Fi + USB tether | 2.1.0 | 2 | 82.60 |
| All three | 2.1.0 | 3 | 99.04 |
| All three | 2.0.1 | 3 | 74.26 |

## What changed with adaptive scheduling?

With all three adapters, the average longest wait between consecutive ordered 512 KiB blocks fell from **2.71 s to 1.10 s**, excluding the wait for the first byte. This matters when an extractor needs the next block in order.

In the closest back-to-back comparison on the same range, throughput moved only from 72.31 to 73.23 Mbps, while the longest gap fell from 3.01 to 1.48 seconds. Network variation could explain part of the difference between the overall averages.

## Method and limits

Each of the 21 trials read 48 MiB of a public Acer download into memory. SHA-256 values matched across repeated reads of the same byte range. The trials excluded disk writes and archive extraction. These short samples on one machine cannot predict sustained speeds on another connection.

To compare your setup, use the same large direct link and alternate between a single home adapter, both home adapters, and one home adapter plus a cellular tether. Repeat each configuration, watching data usage. Compare elapsed time as well as peak speed.

[Back to TwinPort](README.md)
