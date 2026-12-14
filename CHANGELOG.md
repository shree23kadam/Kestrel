# Kestrel releases

Finish existing jobs in their original version before switching. Each version uses its own local state.

## [3.0.1](https://github.com/shree23kadam/Kestrel/releases/tag/v3.0.1)

The installer, browser extension, repository links and documentation now use Kestrel consistently. Load the matching extension for this version. The download and extraction engines are unchanged.

## [3.0.0](https://github.com/shree23kadam/Kestrel/releases/tag/v3.0.0)

Version 3.0.0 adds a Windows installer for your account, Start menu shortcuts and an optional desktop shortcut.

## [2.6.0](https://github.com/shree23kadam/Kestrel/releases/tag/v2.6.0)

Kestrel now assigns larger ranges to available workers and starts fewer threads for small files. On Windows, direct range downloads of 8 MiB or more can overlap up to eight disk writes. Kestrel checks completed write lengths before saving a checkpoint.

Since 2.2.1, the app also adds per-adapter speed limits, daily and monthly allowances, selective ZIP extraction, optional HTTP/2 and HTTP/3 for HTTPS ranges, a local dashboard and torrent support. Use an unmetered connection for torrents. Peers can see your IP and transfers may upload data.

**Upgrading** — Finish saved jobs in the original app. Version 2.6.0 starts with a separate queue and settings. Set your mobile data limits again before downloading.

## [2.2.1](https://github.com/shree23kadam/Kestrel/releases/tag/v2.2.1)

Adds direct extraction of Zstandard-compressed ZIP entries alongside Stored and Deflate entries. Advanced extraction still downloads the archive first.

## [2.2.0](https://github.com/shree23kadam/Kestrel/releases/tag/v2.2.0)

Adds Advanced extraction for multipart archives. This mode stores the archive before extraction and needs temporary disk space. Streaming ZIP and TAR remain available.

## [2.1.0 · Adaptive scheduling](https://github.com/shree23kadam/Kestrel/releases/tag/v2.1.0)

Adapters sharing a gateway share a request pool. Independent routes ramp up separately. Requests adjust from 512 KiB to 4 MiB. Eligible transfers can retry a delayed block on another adapter, which may use extra data. The dashboard shows smoother speeds and finer progress updates.

## [2.0.1 · Numbered copies](https://github.com/shree23kadam/Kestrel/releases/tag/v2.0.1)

When the target file or extraction folder exists, Kestrel keeps it and gives the new copy a numbered name. History shows the final destination.

## [2.0.0 · Desktop dashboard](https://github.com/shree23kadam/Kestrel/releases/tag/v2.0.0)

Adds light and dark themes, a queue, scheduled starts, saved jobs, transfer reports, speed limits, adapter budgets, direct TAR extraction and optional Chrome or Edge integration.

## [1.0.0 · First Windows release](https://github.com/shree23kadam/Kestrel/releases/tag/v1.0.0)

Download across multiple IPv4 adapters, pause individual connections or the whole job in the current session, verify files using SHA-256 and extract supported ZIP files directly to a folder.

