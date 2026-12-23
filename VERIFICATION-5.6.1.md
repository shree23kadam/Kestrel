# Kestrel 5.6.1 verification

## Before publication

- Source unittest discovery: 139 tests passed. An initial Windows temporary-directory cleanup failure in test_slots passed individually and on the full rerun.
- Exact staged executable: 139 embedded tests passed; WebView2 smoke passed controls, Settings, preview and history. Updater tests include numeric ordering, prerelease/downgrade rejection, SHA-256/size validation and corrupted installer rejection.
- Desktop HTTP regression: durable acceptance, lost in-memory acknowledgement, persisted job without receipt, removed receipt returning 204 on ownership and repeated claims, paired-origin rejection and open status route.
- Worker regression: lost replies, restart, cancellation retry, decline, removal before cancellation/retry and downloads permission denial.
- Real Chromium, Chrome, Brave and Edge fixtures: accepted ownership before cancellation, simultaneous downloads, one bypass, excluded site and offline fallback.
- Real packaged desktop + real Chromium: disposable app/browser profiles, exactly one accepted job, browser copy interrupted, fixture.bin output and 4 MiB bytes verified as SHA-256 5a88cdf6f17b946f505ab4774fed05e88d6d8d5d99d087dac4593425893c09d2. Fixture and profiles removed afterwards.
- Real loopback BitTorrent: selected-file and magnet transfers verified bytes, piece completion and skipped-file cleanup.

## Installation

GitHub publication precedes installation on this PC. Installed startup, native host and shared extension checks are recorded after installation.

## Limits

Real combined decline/offline cases remain covered by separate desktop/worker and real-browser fixtures, not the combined desktop fixture. Real browser process restart, app crashes around acceptance, interactive permission grant/revocation and dual-adapter torrent benchmarks remain unverified. No authenticated request-context or POST-body replay. Tombstones have no automatic pruning. Final ownership recheck is not an atomic transaction with concurrent removal. Builds are unsigned; store publication requires external access.

5.6.0 remains immutable. Shared profile stays at 4.0.0; extension 5.2.2 uses the same shared installation path and identity.
