# Kestrel 5.8.1 Verification Report

- **Date:** 2026-12-30
- **Version:** `5.8.1` (SemVer PATCH; queue-compatible with `4.0.0` / `5.x`, no profile migration)
- **Signing:** Builds are **unsigned** (`Kestrel-5.8.1.exe`, `Kestrel-Setup-5.8.1.exe`, `KestrelHost.exe`).
- **Extension:** Refreshed to `5.2.5` (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`); same shared folder, identity and native host.

## Build & Release Assets (`releases\v5.8.1\`)

- Staging directory: `C:\Users\shree\OneDrive\Documents\ChatGPT\Projects\Kestrel\build\Kestrel-5.8.1-001a5224da454cfaba618ed5fcbb1b3a`
- `Kestrel-5.8.1.exe`: `d1a60d205f97c0ff6271290e8f57f2887b3567b0da14da41c5e2a4c316f77174`
- `Kestrel-Setup-5.8.1.exe`: `218cbf1bd1c2bbb94e5675aa86cfc4457375fb4eb9dbdd8fac2e9b86103061e3`
- `KestrelHost.exe`: `b8a0270392a4e8bb617a7b1918018f7d86e2cd7bd45e1ae7637fcb6086383bb3`
- `SHA256SUMS.txt`: all 11 listed assets verified (`BAD=0`).

## Test & Verification Summary

| Check | Result | Notes |
| --- | --- | --- |
| `python -m unittest discover -q` (with `PYTHONPATH=build\deps240`) | **161/161 OK** | 139 existing + 22 new (`test_capture_repair` gained stale-overwrite case) |
| Packaged `Kestrel-5.8.1.exe --self-test` | **139/139 OK** (exit 0) | Log: `%LOCALAPPDATA%\Kestrel\5.8.1\self-test.log` |
| Packaged `Kestrel-5.8.1.exe --smoke` | **PASS** (exit 0) | WebView2 startup, controls, settings, history charts; log: `%LOCALAPPDATA%\Kestrel\5.8.1\smoke.txt` |
| `regression_universal.py` | **13/13 PASS** on a disposable sandbox with bundled `5.2.5` Browser; on this PC it is expected to report stale `5.2.4` until the user clicks **Update now** | Requires `LOCALAPPDATA` pointing at a sandbox whose `Programs\Kestrel\Browser` path hashes to the real extension ID for the derived-origin check; live check deferred to post-update |
| `regression_handoff.py`, `regression_torrent.py`, `regression_pause_lock.py`, `regression_matrix.py`, `regression_continue.py` | **PASS** (exit 0) | Run with `PYTHONPATH=build\deps240` |
| `regression_preview.py` | **PASS** (exit 0) | Run with system Python + Playwright |
| `regression_native.cjs`, `regression_browser.cjs`, `regression_ownership.cjs`, `regression_selfheal.cjs`, `regression_popup_ui.cjs`, `regression_chromium.cjs` | **PASS** (exit 0) | No harness changes needed for 5.8.1 |
| `regression_desktop_e2e.cjs`, `regression_brave_e2e.cjs` | **PASS** (exit 0) | `KESTREL_EXE` = packaged exe, `KESTREL_FIXTURE_IP=192.168.0.103`, `KESTREL_FIXTURE_ADAPTER=Wi-Fi` |
| `regression_update_dialog.cjs` | **PASS** (exit 0) | `KESTREL_PLAYWRIGHT` set to the Playwright module path |

## Test harness environment prerequisites (5.8.1)

- `KESTREL_EXE` = full path to `Kestrel-5.8.1.exe`
- `KESTREL_VERSION` = `5.8.1`
- `KESTREL_PLAYWRIGHT` = `C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright`
- `KESTREL_FIXTURE_IP` = `192.168.0.103`
- `KESTREL_FIXTURE_ADAPTER` = `Wi-Fi`
- `PYTHONPATH` = `build\deps240` for Python regressions; system Python for `regression_preview.py`

## Install / Uninstall Audit

- **Not performed on this PC** at the user's request, so the update reminder popup and **Check for updates** button can be tested against the newly published `v5.8.1` release while `5.8.0` remains installed.
- The packaged installer was compiled with Inno Setup (`build\installer581\Kestrel-Setup-5.8.1.exe`) and its shared-extension freshness logic was reviewed; `BrowserHashes.iss` is generated from the actual `Browser\*` bytes and `build.ps1` fails if it drifts.
- Live state preserved: `HKCU\Software\Kestrel\Launcher` points back at `Kestrel-5.8.0.exe` (`f6b390d1...e7e0`); `%LOCALAPPDATA%\Kestrel\4.0.0` queue, preferences, startup preference and `update-reminder.json` restored byte-for-byte; shared Browser remains at `5.2.4`.

## Coverage Gaps

- Real simultaneous dual-adapter aggregation (~500 MB authorized public torrent).
- Signed Chrome Web Store listing and store IDs (Phase D deferred).
- Authenticated GET/POST/blob/generated-download replay.
- Interactive downloads permission grant/revocation and real browser restart/upgrade during handoff.
- 24h+ soak and a live manual click of the installed **Check for updates** against a newer published release (this is exactly what the user is testing now).
- `regression_universal.py` against the live install after the user clicks **Update now** (shared Browser `5.2.4` -> `5.2.5` refresh and byte parity).