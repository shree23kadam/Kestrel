# Kestrel 5.6.0 — Independent Review

Date: 2026-12-24. Reviewer: independent agent. Source reviewed: `versions/v5.6.0` (identical to public clone at tag `8ede5d4`). Installed build also inspected: `%LOCALAPPDATA%\Programs\Kestrel\5.6.0\Kestrel-5.6.0.exe`.

> **Corrections (2026-12-27):** Several classifications below were not supported by the code. See [Corrections to unsupported conclusions](#corrections-to-unsupported-conclusions-2026-12-27) before acting on B2, R6, the coverage gap on pause-all, or the related ratings. The original text is preserved for auditability.

## What I actually tested

- `python -m unittest discover` on source tree: **139 tests, OK** (50.0 s).
- Packaged executable `--self-test`: **139 tests, OK** (63.8 s), log at `%LOCALAPPDATA%\Kestrel\5.6.0\self-test.log`.
- `regression_torrent.py`: PASS (local torrent + magnet, selected bytes, skipped cleanup, piece verification).
- `regression_handoff.py`: PASS (status, pending/decision, renewal, mirror validation, private report, durable ownership/receipt recovery).
- `regression_ownership.cjs`: PASS (lost ack, worker restart, cancellation retry, decline).
- `regression_native.cjs`: PASS (installed shared extension identity + native host in Chromium/Chrome/Brave/Edge).
- Installed executable SHA-256 matches published `SHA256SUMS.txt` (`15245a82...`).
- Inspected installed native host manifest, shared extension manifest (5.2.1), real user queue directory (not modified).
- Static review of `native240.py`, `manager.py`, `desktop.py`, `transfer.py`, `advanced.py`, `defender.py`, `updater.py`, `Launcher.cs`, `setup.iss`, browser scripts.

Not tested (limitations): real installed-desktop + real-browser end-to-end acceptance (only mock fixture receiver was exercised by `regression_chromium.cjs` design; I did not run it against the installed app), real power actions, dual-adapter torrent, authenticated downloads, interactive optional permission, expiring links, browser/desktop upgrade during handoff, ~500 MB public torrent.

## Confirmed bugs

### B1 — Stale browser ownership after job removal (High)
- **Impact:** A browser download can be cancelled even though the desktop job was removed, causing the file to disappear on both sides. Also lets a removed job be "accepted" again.
- **Source:** `manager.py` `action()` `remove` branch (around the file cleanup) and `desktop.py` `Handoff.claim()` idempotency check.
- **Evidence:** `action("remove")` unlinks `job-<uid>.json`, jsonl, report, private files but never `receipt-<uid>.json`. `Handoff.claim()` returns `201` (accepted) when `uid in manager.jobs OR receipt file exists`. `regression_handoff.py` only removes from in-memory `m.jobs` (not files), so it does not catch the on-disk removal case.
- **Repro:** enqueue a handoff job, remove it via UI (Cancel/Remove), then trigger the same browser handoff id again (or retry). Desktop returns `201`; browser proceeds to `owned` phase and cancels its copy, but no desktop job/file remains.
- **Expected:** After removal, claim should return `404` so the browser resumes its own transfer.
- **Fix:** unlink `receipt-<uid>.json` in the `remove` branch; optionally gate claim on `job-<uid>.json` existence. Regression: remove a handoff job on disk, then assert `/ownership` returns 404 and `/claim` creates a fresh job.

### B2 — Pausing every torrent adapter can raise an unhandled exception (Medium)
- **Impact:** Job fails/crashes if the user pauses all selected adapters during a torrent transfer instead of pausing gracefully.
- **Source:** `native240.py` `torrent()` adapter reconfiguration block calls `torrent_config(active, ...)` with `active=[]`; `torrent_config()` raises `ValueError("Select unmetered connections for P2P.")` when `not links`.
- **Fix:** Guard the reconfiguration: if `active` is empty, pause the handle and wait (or treat as global pause) instead of reconfiguring. Regression: toggle all adapters off mid-transfer and assert the job enters Paused, not Failed.

### B3 — `manager.start` failure path mutates the job object in place (Low/Medium)
- **Impact:** On thread-start failure, `j.clear()` wipes the live job dict before re-applying `old`; concurrent readers (UI snapshot) can observe an empty job. Also `old=j.copy()` is shallow.
- **Source:** `manager.py` `start()` exception handler.
- **Fix:** Replace the job atomically (`self.jobs[uid] = dict(old, state="Failed", ...)`) instead of `j.clear()`. Regression: force `threading.Thread.start` to raise and assert the job record remains readable and state=Failed.

### B4 — Dead "direct capture" path in the extension (Low usability)
- **Impact:** `Browser/click.js` sends `{action:'direct',url}` to the service worker, but `send.js` never handles `direct`, so the message resolves to `undefined` and always falls back to a normal browser download. The feature appears to exist but does nothing.
- **Source:** `Browser/click.js`, `Browser/send.js` (no `onMessage` handler for `direct`).
- **Fix:** Either implement the handler or remove the click-interception code. Regression: click a downloadable link in review mode and assert either a Kestrel handoff starts or the fallback is intentional/documented.

### B5 — Review popup can be opened by any `chrome-extension://` origin (Low security)
- **Impact:** Any installed extension can POST `/review` and open a Kestrel review popup / enqueue flow; only `/capture` (autoStart) checks the pairing file. Trust boundary is weaker than documented.
- **Source:** `desktop.py` `Handoff.do_POST()` `/review` handling vs `Manager.capture()`.
- **Fix:** Require the same pairing-file origin match for `/review` as for capture, or restrict to the registered extension origin. Regression: POST `/review` from an unpaired origin and assert 400.

### B6 — Orphaned receipt files accumulate (Low, hygiene)
- **Impact:** Over many removals, `receipt-*.json` files remain; combined with B1 this causes stale acceptance. Even after B1, cleanup is needed.
- **Source:** `manager.py` `action()` remove branch (missing receipt unlink).
- **Fix:** unlink receipt in remove (same as B1).

## Suspected risks (not confirmed)

- **R1 Torrent adapter aggregation is configuration, not measurement.** `native240.py` `torrent_config` builds interface lists and `RangeClient` estimates per-peer bytes from `peer.total_download` deltas. `BACKLOG.md` already flags this as unverified. No change in 5.6.0 proves per-adapter throughput.
- **R2 Optional `downloads` permission.** `manifest.json` lists `downloads` under `optional_permissions`; `popup.js` requests it on save. If the user denies or the permission is revoked, `send.js` calls to `chrome.downloads.*` throw and handoff silently fails. Fixtures grant it in-manifest, so interactive denial was never exercised.
- **R3 Resume identity for torrents** includes job id, hash, and selected file set, but not adapter set or libtorrent resume data. Changing adapters between runs relies on piece re-check; not explicitly tested.
- **R4 `publish()` rename loop** retries on `PermissionError` up to 7 times; on Windows a lingering handle could still fail after retries and raise, failing a job whose data is already staged.
- **R5 `recycle_output` / `delete_output`** rely on `SHFileOperationW`; if recycling is unavailable the flags may suppress the error UI rather than warn (comment says "warn", flags include no-error-ui). Not verified.
- **R6 `mutex`/`AppMutex`** are both named `Local\Kestrel_4_0_0` across all 5.x versions. This is consistent and gives single-instance behavior, but the name is misleading and could cause confusion during parallel version testing; not a functional bug.
- **R7 Completion power actions** execute `shutdown.exe` outside the manager lock after computing `info`; if state changes between lock release and execution, the action may run against a stale plan. Low likelihood.

## Known limitations (documented, not bugs)

- No signed browser-store listing / store-driven updates; unpacked users reload once after extension changes.
- No cookie/auth/referrer/POST-body replay; authenticated, blob/data, browser-generated downloads stay in the browser.
- Only Ethernet was connected during verification; dual-adapter torrent, disconnection recovery, and ~500 MB public-torrent benchmarks remain unverified.
- Completion power actions were mocked (no real shutdown/restart/sleep executed).
- Builds are unsigned (SmartScreen warnings expected).
- `regression_matrix.py` is exploratory and not counted as a passing suite.

## Coverage gaps

- No single end-to-end flow from a real browser through the installed desktop app (fixtures use a mock receiver; native-host tests are separate). The verification claim "browser handoff fixtures passed in Chromium/Chrome/Brave/Edge" is true for the fixture receiver, but does not prove installed-app acceptance.
- No test of the interactive optional-permission denial path.
- No test of browser/desktop restart or upgrade during an active handoff.
- No test of expiring links.
- No test of cancel-all-adapters during torrent (B2).
- No test of job removal followed by re-claim (B1).

## Ratings

- **Correctness and reliability: 8/10** — 139 automated tests pass on both source and packaged exe; real loopback torrent and handoff fixtures pass; updater ordering/prerelease/downgrade/corrupted-installer tests pass. Deducted for B1–B3 and unverified e2e installed flow.
- **Data safety: 7.5/10** — strong staging (`validate_tree`, `state.json` identity, atomic writes, disk-space checks, recycle-based deletion, hash verification). Deducted for B1 (stale acceptance can cancel browser copy with no desktop job), B2, and torrent cleanup edge cases not independently verified.
- **Browser integration: 7/10** — well-designed durable ownership/receipts with recovery; real four-browser fixture tests. Deducted for B1, B5, optional-permission gap, and lack of installed-app e2e proof.
- **Torrent support: 7/10** — real selected-byte verification and skipped-file cleanup including boundary pieces, offline mode, magnet metadata. Deducted for B2, unmeasured adapter aggregation, and incomplete-metadata/empty-selection edge cases not tested.
- **Usability: 7/10** — unified Download & extract, contextual torrent controls, compact concurrency, completion actions, settings. Deducted for B4 (dead click feature), experimental features not clearly marked, and misleading mutex naming.
- **Release readiness: 8/10** — published with verified hashes/sizes, prior 76 hashes unchanged, queue preserved, startup enabled, only 5.6.0 registered. Deducted for unsigned binaries and the coverage gaps above.

**Overall: 7.5/10.** Kestrel 5.6.0 is a substantial, well-tested release with strong data-safety engineering, but the browser-ownership durability claim has a concrete hole (B1) that should be fixed before the next release, and several "verified" behaviors are fixture/mock-based rather than end-to-end.

## Top five next actions

1. Fix B1 (receipt cleanup on removal) + add regression test for remove-then-reclaim.
2. Fix B2 (pause-all-adapters during torrent) + test.
3. Run `regression_chromium.cjs` against the installed desktop app (not just the mock receiver) to close the e2e gap; document the result.
4. Exercise the interactive optional-permission denial path and make failure mode explicit in the UI.
5. Measure real dual-adapter torrent throughput on an authorized ~500 MB torrent before claiming aggregation; update BACKLOG/verification docs accordingly.

## Conclusion

The 139-test suite and the real loopback fixtures genuinely pass on the exact packaged binary I tested. The main substantive defect is stale ownership acceptance after removal (B1), which directly matches the review priority about downloads disappearing. Everything else is either a moderate edge-case bug (B2–B3), a dead feature (B4), a trust-boundary gap (B5), or a documented/known limitation. I did not perform a complete security audit and did not treat untested behavior as verified.

## Corrections to unsupported conclusions (2026-12-27)

Verified against `versions/v5.6.2` (whose `transfer.py`, `manager.py` and `native240.py` pause/lock logic are unchanged from `5.6.0` in the areas cited) and backed by new regression `versions/v5.6.2/regression_pause_lock.py` (PASS).

1. **B2 and coverage gap "cancel-all-adapters during torrent" are not established bugs.** The reviewer inferred a crash from `native240.py` `torrent_config(active, ...)` with `active=[]`. Ordinary pause-all uses `PauseControl.toggle()` without a link argument, and `transfer.py` `PauseControl.checkpoint()` (`transfer.py:120`) waits while paused before any adapter reconfiguration runs; `checkpoint(stop)` also exits cleanly on cancellation. `regression_pause_lock.py` asserts that pause-all blocks `checkpoint()` and resumes only after toggle-off, and that stop interrupts it with `Cancelled`. The defensive `native240.py` guard shipped in 5.6.1 is extra protection, not proof of the claimed crash. Removing B2 from the confirmed list also removes the related deductions under Correctness, Data safety, Torrent support and the "Fix B2" top action.
2. **The claimed `manager.start` concurrent empty-job UI race is not established.** Normal startup, snapshot and tick access all share `Manager.lock` (`manager.py:96`, `RLock`; `start()` at `manager.py:271`, `snapshot()` at `manager.py:715`, `tick()` at `manager.py:621`). `regression_pause_lock.py` asserts reentrancy and that snapshot/tick wait on the same lock while it is held. B3's atomic replacement of the failed job record (`j.clear()` removal) remains a valid defensive cleanup, but the reported concurrent-reader race is not supported by normal call paths.
3. **R6 / `Local\Kestrel_4_0_0` is a compatibility detail, not a defect.** Both `AppMutex` in `setup.iss` and the desktop single-instance mutex intentionally share that name across 5.x versions so concurrent installs/updates cannot start conflicting instances against the shared `4.0.0` profile. It is not a functional bug and should not be counted against Usability; renaming it would risk permitting conflicting instances.
4. **Corrected resolution:** B1, B3, B4, B5 and B6 were addressed in 5.6.1 / 5.6.2; B2 is not a confirmed 5.6.0 bug. Unverified items remain listed honestly in `BACKLOG.md` and `Report/Kestrel-5.6.2-verification.md`.