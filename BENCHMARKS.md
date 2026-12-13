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
