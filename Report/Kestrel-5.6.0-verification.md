# Kestrel 5.6.0 verification

Desktop 5.6.0, independent browser extension 5.2.1. Shared queue/profile format and loopback protocol 1 remain compatible. Ownership protocol 2 is optional; old apps retain browser handling. Previous source versions and release archives are preserved.

## Implemented

- Torrent file/size preview and selection for local torrents and magnet metadata. Files receive libtorrent priorities; publication verifies selected completion and removes skipped output. Correct selected-byte progress and completion even when skipped files already exist in staging. Resume identity includes the selection.
- Experimental torrent interface binding, adapter pause/reconfiguration and endpoint-based traffic estimates. These are not evidence of dual-adapter aggregation or a speed improvement.
- Persistent browser handoff IDs, idempotent durable desktop receipts, ownership lookup, worker/startup recovery, cancellation retry and offline browser fallback. Desktop acceptance remains available after the queue record is removed.
- Native launcher checks the registered executable digest, accepts only status/launch commands from the shared extension identity, and is registered for Chrome, Edge and Brave. Launch detaches the desktop process so messaging pipes close immediately. Installer updates the shared extension in place without downgrading a newer extension.
- Automatic, ask-first and browser-only modes, exclusions, one-download bypass, launcher status and recovery controls. Fixed stale state after pausing a real browser download; serialized bypass consumption. Refresh final download metadata before claiming. Expire abandoned desktop review claims.
- Included the earlier unpublished UI batch: unified Download & extract output, contextual torrent controls, experimental scheduling in Settings, compact queue concurrency and completion actions alongside downloads. Power calls are mocked during tests.

## Verification

- Exact packaged executable: 139 automated tests pass. Includes download integrity, failure paths, updater numeric ordering, prerelease/downgrade rejection, corrupted installer rejection and profile behavior.
- Installed executable: WebView2 startup, controls, Settings, preview, update control and history smoke pass with disposable data. The real Check for updates button fetched GitHub successfully. Native launch returned immediately and started installed 5.6.0. The registered 5.4.0 uninstaller completed successfully; only 5.6.0 remains registered. The existing queue record is byte-identical to its backup and enabled startup points to 5.6.0. Native messaging passed again in all four browsers after removing 5.4.0.
- Real loopback BitTorrent seeder: local torrent and magnet metadata transfer selected bytes into empty staging, verify piece completion and remove skipped files, including a shared boundary piece.
- Real Chromium, Chrome, Brave and Edge disposable profiles: desktop ownership acknowledged before actual browser cancellation; two simultaneous downloads; one bypass consumed once; site exclusion; offline fallback resumes the browser.
- Real installed shared extension identity and registered native-host status checked separately in Chromium, Chrome, Brave and Edge. Chrome uses its supported DevTools unpacked-loading test API. Existing user browser profiles are never edited.
- Desktop HTTP tests: delayed acceptance/decline, repeated claims, persisted receipts and recovery after in-memory state is cleared. Worker mocks use independent download snapshots and test lost acknowledgement, worker restart, cancellation retry and decline.
- Archive/Defender exploratory matrix exercised normal and failure outputs. Its Windows-console Unicode printing errors were harness output issues; it is not counted as an additional passing test suite. Packaged tests cover Unicode files and invalid content.

## Remaining and coverage limits

- No signed browser-store listing or store-driven updates/onboarding; store credentials and review are external dependencies. Existing unpacked users reload the same shared folder once after this extension update.
- No cookies, authorization headers, referrer replay or POST-body capture. Authenticated, POST, blob/data and browser-generated downloads require browser handling. This is not universal request replay.
- Only Ethernet is connected. Actual simultaneous Wi-Fi/Ethernet torrent traffic, disconnection recovery and the requested approximately 500 MB public-torrent CPU/RAM/speed comparison remain unverified. Do not infer bandwidth aggregation from the binding configuration or estimated counters.
- Headless download fixtures grant downloads permission in their temporary manifest. Popup preference saving is tested, but the browser's interactive optional-permission confirmation and store onboarding are not automated by this fixture.

No real power action was executed. User downloads were excluded from fixtures. The shared existing profile is retained; new torrent choices and ownership receipts are optional additions. Automatic output preference migration preserves queued jobs.

## Publication

Published as the latest stable [v5.6.0](https://github.com/shree23kadam/Kestrel/releases/tag/v5.6.0), commit `8ede5d4a0c214f534fbf2e5948f1bb0bb40eb4f5`. All seven remote asset digests and sizes match local files. All 76 prior executable hashes remain unchanged. The existing queue is unchanged after publication.
