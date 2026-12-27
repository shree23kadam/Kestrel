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

- Published GitHub v5.6.1 first at commit 16dcf5b3d425d08f4af8214b651a8fd4e83617bf; verified all seven remote asset sizes and SHA-256 digests against local release files.
- Downloaded the installer from that GitHub release using the updater; installer SHA-256 and size validation passed before installation.
- Installed 5.6.1 on this PC. Installed executable and shared extension files match the verified release; shared extension remains 5.2.2 with its existing identity.
- Installed executable WebView2 smoke passed. Real Chromium-to-installed-app handoff passed with exactly one job and the expected filename and 4 MiB output hash above.
- Native messaging from Chromium, Chrome, Brave and Edge passed, including after removing the older installation.
- Removed 5.6.0 with its registered uninstaller; only 5.6.1 remains registered. Enabled startup now targets 5.6.1. Original queue and settings remain byte-for-byte unchanged.
- After publication, all 76 archived executable hashes and the published 5.6.0 executable hash remain unchanged.
- Live installed Check for updates button interaction could not be confirmed with UI automation in this session. Packaged control smoke, updater tests and actual GitHub installer download/verification passed; the live click remains a manual verification gap.

## Limits

Real combined decline/offline cases remain covered by separate desktop/worker and real-browser fixtures, not the combined desktop fixture. Real browser process restart, app crashes around acceptance, interactive permission grant/revocation and dual-adapter torrent benchmarks remain unverified. No authenticated request-context or POST-body replay. Tombstones have no automatic pruning. Final ownership recheck is not an atomic transaction with concurrent removal. Builds are unsigned; store publication requires external access.

5.6.0 remains immutable. Shared profile stays at 4.0.0; extension 5.2.2 uses the same shared installation path and identity.
