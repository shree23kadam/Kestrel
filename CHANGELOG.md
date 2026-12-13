# TwinPort releases

Finish existing jobs in their original version before switching. Each version uses its own local state.

## [2.2.1](https://github.com/shree23kadam/TwinPort/releases/tag/v2.2.1)

Adds direct extraction of Zstandard-compressed ZIP entries alongside Stored and Deflate entries. Advanced extraction still downloads the archive first.

## [2.2.0](https://github.com/shree23kadam/TwinPort/releases/tag/v2.2.0)

Adds Advanced extraction for multipart archives. This mode stores the archive before extraction and needs temporary disk space. Streaming ZIP and TAR remain available.

## [2.1.0 · Adaptive scheduling](https://github.com/shree23kadam/TwinPort/releases/tag/v2.1.0)

Adapters sharing a gateway share a request pool. Independent routes ramp up separately. Requests adjust from 512 KiB to 4 MiB. Eligible transfers can retry a delayed block on another adapter, which may use extra data. The dashboard shows smoother speeds and finer progress updates.

## [2.0.1 · Numbered copies](https://github.com/shree23kadam/TwinPort/releases/tag/v2.0.1)

When the target file or extraction folder exists, TwinPort keeps it and gives the new copy a numbered name. History shows the final destination.

## [2.0.0 · Desktop dashboard](https://github.com/shree23kadam/TwinPort/releases/tag/v2.0.0)

Adds light and dark themes, a queue, scheduled starts, saved jobs, transfer reports, speed limits, adapter budgets, direct TAR extraction and optional Chrome or Edge integration.

## [1.0.0 · First Windows release](https://github.com/shree23kadam/TwinPort/releases/tag/v1.0.0)

Download across multiple IPv4 adapters, pause individual connections or the whole job in the current session, verify files using SHA-256 and extract supported ZIP files directly to a folder.

