# Kestrel backlog

## Implemented in 5.8.6

- Fast reconnect resume: in-process verified-prefix anchor (keyed by state.json path + stage size/mtime) skips re-hashing already-verified bytes on same-process verify/reconnect; `state.json` keeps byte-0 rolling hash/block invariants so cold starts/external changes still verify from byte 0. Expected-SHA256 jobs still use full byte-0 verification.
- Verify UX: kept `Written <done>/<total>` visible during verify with a separate verification meter; `Resume`/`Verify & continue` remain normal path, added `Full re-check` for intentional byte-0 re-verification.
- Archive refinement: expanded archive preview/force-extract to ZIP/TAR/RAR/7Z/TAR.GZ/TGZ/GZ/TAR.XZ/TXZ/TAR.BZ2/TBZ2/TAR.ZST/TZST using Worker `list` (SharpCompress) for non-ZIP/TAR formats; staged extraction prunes unselected files.
- RAR pipeline: detect RAR4/RAR5 signatures at offset 0 (no EOCD/footer scan), read entry names from libarchive headers, sanitize traversal/unsafe names, one output stream per header, clear error on header encryption; no raw single-stream RAR fallback.
- Extract-while-downloading (best effort): eligible single-file/non-multipart/no-password/no-selection/no-strict/no-SHA/no-existing-partial RAR/7z/tar.* jobs download sequentially to a temp archive while `Worker.exe follow` extracts; falls back to staged download-then-extract when stream parsing/resume state is incompatible.
- Tests: added `test_fast_resume.py` and `test_archive_refinement.py`; source suite 177 pass, packaged self-test 142 pass, smoke pass.


## Implemented in 5.8.2

- Streaming ZIP resume fix: `Verify & continue` and Resume reuse completed entries and the CRC-checked prefix of the unfinished entry instead of restarting that entry from byte zero. Per-entry `{size, crc}` checkpoints are saved every 32 MiB and on cancellation; legacy partial files without a checkpoint are verified against the decompressed archive prefix before appending, and corrupt prefixes are discarded. `done` / `verified` are monotonic across resume. Shared extension stays at `5.2.5`.
- Test coverage: new `regression_zip_resume.py` (disposable data) plus `ZipResumeTests` in `test_transfer.py`.

## Implemented in 5.8.1

- Shared extension freshness: `setup.iss` now detects equal-version content drift (missing or changed shared extension files) and refreshes the shared `%LOCALAPPDATA%\Programs\Kestrel\Browser` folder, while never downgrading a newer extension. Fixes the 5.8.0 stale `popup.js` loophole that kept the **Update Kestrel** button opening GitHub releases instead of the styled `update.html` popup.
- Shared extension bumped `5.2.4` -> `5.2.5` so the installer's version comparison refreshes shared bytes on upgrade; unpacked browsers reload once. Extension identity, folder and native host unchanged.
- Test coverage: `regression_universal.py` now asserts byte parity between the installed shared Browser folder and the bundled one; `test_capture_repair.py` asserts stale files are overwritten.

## Implemented in 5.8.0

- Hot-add-safe connection management: `manager.py::_scan()` classifies adapter diffs (additions never stop active jobs; same-name IP/gateway changes refresh routes; genuine required-link loss debounced across 2 scans / ≥ 6 s; `staged`/`verify`/`extract` phases guarded), `change_link()` adds warm-up grace and a clear message when `control.remote` is unavailable, and `start()` is resume-aware.
- Preflight "Checking existing data": `VerifyPlan` in `transfer.py` verifies `.kestrel-<id>/output` in 2 MiB chunks before HTTP range requests, salvages valid prefixes and sparse verified islands, skips verified blocks in `write_ranges()`, adds per-entry extraction receipts in `advanced.py`, emits `verify` phase progress for torrents in `native240.py`, and requires explicit per-download consent before adopting matching pre-existing destination files.
- Styled update reminder popup: `update.html` and `UpdatePopup` matching `popup.html` with **Update now**, **Remind later** (24 h), **Skip this version** (version-scoped), and **Close**, backed by `%LOCALAPPDATA%\Kestrel\4.0.0\update-reminder.json`, replacing `confirm()` on manual **Check for updates** and unifying extension `Update Kestrel` (`/update`).
- Browser capture repair: one-click **Install / repair capture** (`repair_browser_capture`) in Settings → Browser, fixed empty-state **Set up browser capture** navigation to `prefTab(2)`, and verified extension popup controls. Extension remains at `5.2.4` (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`).

- Test harness reconciliation (test-only, no app/release change): corrected stale `/status` mocks (`protocol: 1`), popup preference wait, and hardcoded version assertions in `regression_ownership.cjs`, `regression_browser.cjs`, `regression_selfheal.cjs`, `regression_chromium.cjs`, `regression_desktop_e2e.cjs` and `regression_brave_e2e.cjs`; full Rule 1 gate now green on the exact published 5.8.0 binary.

See [5.8.0 verification and remaining coverage gaps](Report/Kestrel-5.8.0-verification.md).

## Implemented in 5.7.0 (universal extension)

- Universal-extension batch: shared extension folder keeps a fixed identity (`hfkdpflagbeleengbepeocphilpoagdp`), native host `com.kestrel.launcher` registered for Chrome/Edge/Brave, loopback protocol `127.0.0.1:49371`, and the active desktop exe resolved through `HKCU\\Software\\Kestrel\\Launcher` so the extension needs no per-release update.
- `Launcher.cs` self-heals: if the registered exe path/hash is stale or missing, it auto-discovers the newest valid SemVer desktop exe under `Programs/Kestrel`, verifies its SHA-256, re-registers, then launches. Strict origin check, message-size limit and command allowlist are preserved.
- `desktop.py` self-registers the running exe on startup when the registry does not match, so standalone installs and updaters can never leave the bridge pointed at a removed version.
- `desktop.py` derives the trusted shared-extension origin from the fixed shared Browser path (same SHA-256-of-Unicode-path algorithm) instead of relying solely on `direct-origin.txt`, so automatic capture no longer breaks on a stale pairing file. Arbitrary origins remain rejected; `direct-origin.txt` is retained as a legacy override.
- `desktop.py /status` negotiates protocol range and reports `updateAvailable`/`latestVersion` (cached, non-blocking, using the existing verified updater; no silent install).
- `popup.js` shows "Connected to Kestrel X.Y.Z" plus "Update available (Y)" with a button that triggers the desktop's verified update popup (`/update`, falling back to launcher/GitHub releases if desktop is unreachable).
- `send.js` falls back to a browser download with a clear message when the desktop protocol is unsupported, instead of leaving a paused handoff stuck.
- `setup_extension.ps1` repairs/opens the extension page in Brave, Chrome and Edge in one command.
- Browser manifest bumped `5.2.3` → `5.2.4`; unpacked users reload once, then no per-release reload is required. Extension bytes are preserved across desktop updates when unchanged.
- Added `regression_universal.py` locking the universal contract and no-downgrade invariants.

## Pending (Phase D, store onboarding)

- Signed Chrome Web Store listing with a stable store ID; external-extension install registry entries for Chrome/Edge/Brave pointing at the store ID; store IDs added to `allowed_origins`. Requires store account, signing and review; not a correctness requirement for the unpacked universal extension.

## Implemented in 5.6.2

- Origin gate trusts the registered native messaging host's `allowed_origins` in addition to `direct-origin.txt`; a stale pairing file no longer blocks Brave/Chrome/Edge review, ownership or claim. `autoStart` still requires exact pairing; arbitrary extension origins return 400.
- Extension self-heals `claiming` handoffs older than 15 minutes, resumes paused browser downloads and clears stale outcome; pending review reports a waiting state rather than a false error.
- Toolbar popup requests the optional `downloads` permission on open, shows connection/permission/pending-handoff status and offers one-click "Fix stuck handoffs"; light/dark responsive layout verified.
- `setup_extension.ps1` installs/repairs the shared extension, pairs the origin from the native host manifest and opens Brave's reload page in one command.
- Regression tests `regression_pause_lock.py` establish that ordinary pause-all waits in `PauseControl.checkpoint()` and normal startup/snapshot/tick share `Manager.lock`; review classifications corrected.

See [5.6.2 verification and remaining coverage gaps](Report/Kestrel-5.6.2-verification.md).

## Implemented in 5.6.1

- Durable removed-handoff tombstones; repeated ownership/claim returns decline, with browser ownership recheck before cancellation. Lost acknowledgement and persisted-job recovery retained.
- Paired-origin validation for review/claim routes, compatible local shortcut forwarding, downloads permission guard.
- Removed dormant direct-click interception; automatic capture stays on downloads API.
- Defensive torrent reconfiguration and atomic failed-job record replacement.
- Still pending: receipt pruning, authenticated/POST replay, real dual-adapter benchmarks, broader crash/revocation coverage.

See [5.6.1 verification and remaining coverage gaps](Report/Kestrel-5.6.1-verification.md).

## Implemented in 5.6.0

- Move experimental scheduling to Settings, retaining ordinary network selection.
- Unified Download & extract output and contextual torrent controls; advanced archive support retained.
- Completion actions alongside downloads with explicit scope, supported Force options and cancellable countdown. Tested with mocked power calls.
- Compact concurrency control; remove oversized explanatory scheduling/recovery cards.
- Torrent selection for local torrent files and magnets after metadata; selected progress, completion and skipped-file cleanup verified with real loopback peers.
- Durable browser ownership/recovery, cancellation retries, exclusions, one-download bypass, capture modes and a verified native launcher for the shared unpacked identity.

See [verification and coverage](Report/Kestrel-5.6.0-verification.md).

## Pending

### Independent review follow-up and consolidated needs

These items combine the independent review with existing coverage gaps. A report label is not proof of a reproducible bug. No new release is assigned by this list.

- Define receipt retention/garbage collection without losing unresolved ownership or causing duplicate transfers.
- Exercise interactive permission grant and revocation (denial is covered); show accurate integration status and keep unsupported captures in the browser.
- Review fallback for authenticated GET, POST, blob/data and generated downloads; implement request-context replay only where supported, with appropriate permissions and no credentials in ordinary logs/settings.
- Expand combined real browser-to-installed-app coverage to decline and offline handoffs. Accepted handoff, exact job count, cancellation, output filename/hash, stale-handoff self-heal and popup reset passed against the 5.6.2 packaged executable with real Brave and disposable profiles.
- Expand recovery tests to real browser restart, app crashes around acceptance, desktop upgrade during handoff, expiration, cancellation races and repeated events.
- Expand metadata fixtures: redirects, late Content-Disposition names, Unicode, unknown/zero lengths, minimum-size filters and expiring URLs. Measure handoff delay and initial browser bytes separately from desktop throughput.
- Verify torrent pause-all/resume/stop behavior and adapter changes with real peers. The review's ordinary pause-all crash is not established because checkpoint already waits for adapters.
- Verify thread-start/save failures preserve a coherent job and clean worker bookkeeping. The claimed empty-job UI race is not established because normal startup and snapshot use the manager lock.
- Expand torrent edge tests: invalid/empty selections, metadata timeouts/cancellation, pad/shared-boundary files, changed selection on resume, pre-existing staging, disk exhaustion and failure cleanup.
- Audit temporary Windows file locks during output publication, retry recovery and staged-data preservation.
- Verify recycle/delete failures are reported accurately and user files remain recoverable.
- Audit completion-action cancellation and revalidation immediately before execution; use mocked power calls for regression testing.
- Expand installation/upgrade/uninstall coverage across browser distributions. This PC passed 5.6.1 install, older-version uninstall, preserved queue/settings/startup/extension identity and native messaging in Chromium, Chrome, Brave and Edge. Confirm the live installed update-button click manually.
- Improve labels and recovery messages where experimental behavior or unsupported capture could be misleading; review keyboard/accessibility behavior.
- Consider Windows code signing for release executables/installers. Builds currently remain unsigned; this is a distribution improvement, not a correctness defect.
- Review classifications have been corrected in `Report/Kestrel-5.6.0-independent-review.md`; make automated test scripts portable and fix exploratory console-output errors before counting that matrix as passing.

The legacy single-instance mutex name is intentional shared compatibility, not a confirmed functional bug. Renaming it is not a priority and could permit conflicting app instances.

- Validate experimental torrent multi-adapter operation with two connected independent adapters. Measure actual per-adapter traffic, pause/disconnection recovery and single-versus-dual performance using an authorized public torrent of roughly 500 MB, including CPU, RAM, elapsed time and integrity. Interface binding and endpoint estimates are implemented; measured aggregation is not established.
- Publish signed browser-store listings and stable store identities. Add supported store onboarding and store-driven updates while preserving the shared unpacked installation. Requires store accounts, signing/distribution setup and review.
- Add carefully scoped authenticated/request-context replay where browsers permit it. Cookies, authorization, POST bodies and referrer replay are not implemented. Preserve explicit browser fallback for unsupported downloads.
- Expand end-to-end coverage for expiring links, real interactive download-permission prompts, browser restart/desktop upgrade during handoff and store onboarding. Worker restart/lost acknowledgement and installed native-host compatibility are covered separately.

Research and original acceptance criteria: [universal extension plan](Report/Universal-extension-plan.md). Preserve all earlier source/releases and apply the existing verification and SemVer rules before the next stable release.
