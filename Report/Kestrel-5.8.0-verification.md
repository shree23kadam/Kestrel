# Kestrel 5.8.0 Verification Report

- **Date:** 2026-12-29
- **Version:** `5.8.0` (SemVer MINOR; queue-compatible with `4.0.0` / `5.x`, no profile migration)
- **Signing:** Builds are **unsigned** (`Kestrel-5.8.0.exe`, `Kestrel-Setup-5.8.0.exe`, `KestrelHost.exe`).
- **Extension:** Shared version-independent extension remains at `5.2.4` (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`).

## Build & Release Assets (`releases\v5.8.0\`)

- Staging directory: `C:\Users\shree\OneDrive\Documents\ChatGPT\Projects\Kestrel\build\Kestrel-5.8.0-d2af9346675344e98ef7e63c5a350636`
- `Kestrel-5.8.0.exe`: `f6b390d10e2cb848226af9864c0da2250c0aae25d6020d7d68989f25f5eab7e0`
- `Kestrel-Setup-5.8.0.exe`: `f7b7d6f026c6cf4eca57e8196c916543e375a3152DEC8EAAF5982C1DF83BDA8E` (lowercase in `SHA256SUMS.txt`)
- `KestrelHost.exe`: `d40b261d5753740da2a9fc46041950c8de4d1a76c66990ab230c4d0108147b9e`

## Test & Verification Summary

| Check | Result | Notes |
| --- | --- | --- |
| `python -m unittest discover -q` | **160/160 OK** | Includes 139 existing + 21 new tests (`test_connection_hot_add`, `test_preflight_verify`, `test_updater_reminder`, `test_capture_repair`) |
| Packaged `Kestrel-5.8.0.exe --self-test` | **139/139 OK** (exit 0) | Log: `%LOCALAPPDATA%\Kestrel\5.8.0\self-test.log` |
| Packaged `Kestrel-5.8.0.exe --smoke` | **PASS** (exit 0) | WebView2 startup, controls, settings, history charts; log: `%LOCALAPPDATA%\Kestrel\5.8.0\smoke.txt` |
| Installed `Kestrel-5.8.0.exe --self-test` | **139/139 OK** (exit 0) | Run after `Kestrel-Setup-5.8.0.exe` install |
| `regression_universal.py` | **15/15 PASS** (exit 0) | Verified after install against `HKCU\Software\Kestrel\Launcher` |
| `regression_handoff.py` | **PASS** (exit 0) | `/status` `appVersion: 5.8.0`, ownership, claim, renewal |
| `regression_torrent.py` | **PASS** (exit 0) | Real loopback peer file & magnet |
| `regression_pause_lock.py` | **PASS** (exit 0) | `PauseControl.checkpoint()` & `Manager.lock` |
| `regression_matrix.py` | **PASS** (exit 0) | 48 mode/protection/error matrix cases |
| `regression_preview.py` | **PASS** (exit 0) | Run with system Python + Playwright |
| `regression_native.cjs` | **PASS** (exit 0) | Chromium, Brave, Edge, Chrome native host + shared identity |
| `regression_popup_ui.cjs` | **PASS** (exit 0) | Light/dark 290px & 340px popup |
| `regression_continue.py` | **PASS** (exit 0) | Disposable profile partial/complete preflight verification |
| `regression_update_dialog.cjs` | **PASS** (exit 0) | `update.html` light/dark 552×270, 4 buttons, error recovery, Esc |
| `regression_ownership.cjs`, `regression_browser.cjs` | **PASS** (exit 0) | After adding `protocol: 1` to the `/status` mock (`send.js:111` requires `protocol===1` before claiming) |
| `regression_selfheal.cjs` | **PASS** (exit 0) | Same `/status` mock fix; all 4 self-heal / permission assertions pass |
| `regression_chromium.cjs` | **PASS** (exit 0) | Replaced racy fixed 500 ms popup-preference wait with a storage poll; real Chromium capture, parallel, bypass, excluded-site and offline-fallback flows pass |
| `regression_desktop_e2e.cjs` | **PASS** (exit 0) | Isolated packaged desktop + real Chromium, exact 4 MiB SHA-256; version assertion now derives from `updater.py` |
| `regression_brave_e2e.cjs` | **PASS** (exit 0) | Real Brave + packaged desktop, shared `5.2.4` extension, stale handoff self-heal and popup reset; version assertion now derives from manifest |

## Test harness reconciliation (post-publication, test-only)
Four legacy `.cjs` harnesses failed during the initial 5.8.0 cycle and two E2E harnesses were not run, which conflicted with Rule 1. Root cause was stale mock/harness expectations, not 5.8.0 app code:
- `Browser/send.js:111` requires `info.protocol === 1` from `/status`; `regression_ownership.cjs` and `regression_selfheal.cjs` mocked only `{ownership: 2}`, so `processDownload()` took the resume branch and never claimed.
- `regression_chromium.cjs` waited a fixed 500 ms for popup preference storage (race); replaced with a poll.
- `regression_desktop_e2e.cjs` and `regression_brave_e2e.cjs` hardcoded `5.6.2` and `5.2.3`; now derive versions from `updater.py` and the shared extension manifest.

All harnesses were corrected under `versions\v5.8.0` and the complete Rule 1 gate was rerun on the **exact published 5.8.0 binary** (`f6b390d1...e7e0`): 160/160 source unit tests, packaged `--self-test` 139/139, packaged `--smoke`, installed `--self-test` 139/139, 7 Python regressions, and all 9 `.cjs` regressions — **every command exit 0**. No application code or release asset changed; `v5.8.0` release hashes remain unchanged.

## Install / Uninstall Audit

- Installed `Kestrel-Setup-5.8.0.exe` (`/VERYSILENT`) -> exit 0.
- Verified `/status` returned `appVersion: "5.8.0"`, `HKCU\Software\Kestrel\Launcher` `Path` and `Hash` matched.
- Uninstalled `Kestrel 5.7.0` via `unins000.exe /VERYSILENT` -> exit 0.
- Confirmed only `Kestrel.DownloadManager.5.8.0_is1` remains registered; `%LOCALAPPDATA%\Kestrel\4.0.0` queue and `%LOCALAPPDATA%\Programs\Kestrel\Browser` (`5.2.4`) preserved.

## Coverage Gaps

- Real simultaneous dual-adapter aggregation (~500 MB authorized public torrent).
- Signed Chrome Web Store listing and store IDs (Phase D deferred).
- Authenticated GET/POST/blob/generated-download replay.
- Interactive downloads permission grant/revocation and real browser restart/upgrade during handoff.
- 24h+ soak and live manual click of installed Check for updates against a newer published release.
