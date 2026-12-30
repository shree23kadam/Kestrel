# Kestrel 5.8.2 Verification Report

- **Date:** 2026-12-30
- **Version:** `5.8.2` (SemVer PATCH; queue-compatible with `4.0.0` / `5.x`, no profile migration)
- **Signing:** Builds are **unsigned** (`Kestrel-5.8.2.exe`, `Kestrel-Setup-5.8.2.exe`, `KestrelHost.exe`).
- **Extension:** Unchanged at `5.2.5` (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`); shared folder, identity, native host and bytes preserved.

## Fix

`Verify & continue` and Resume now resume a partially extracted streaming ZIP entry at its CRC-validated prefix instead of truncating it and starting that entry over (`transfer.py`: `ZipResume`, `file_crc`, `verify_zip_prefix`, offset-aware `unpack` / `copy_entry` / `decode_entry` / `stream_zstd`; `manager.py`: `report_progress` with monotonic `done` / `verified` / `verified_prefix`).

- Per-entry `{size, crc}` checkpoints are written every 32 MiB and on cancellation in `.kestrel-<uid>/.kestrel-zip-resume-output.json`, keyed by `state.json` `source` signature.
- Completed entries are CRC-reused; a trailing unvalidated tail beyond a checkpoint is truncated; the unfinished entry appends only remaining bytes.
- Legacy partial files with no checkpoint are verified against the decompressed archive prefix before appending; mismatched prefixes are discarded and re-extracted.
- Progress accounting never rolls backward on `restored` / `verified`.

## Build & Release Assets (`releases\v5.8.2\`)

- Staging directory: `C:\Users\shree\OneDrive\Documents\ChatGPT\Projects\Kestrel\build\Kestrel-5.8.2-b14d34ad16fe4b3e8069d7adfdc41ce0`
- `Kestrel-5.8.2.exe`: `756d7f3da12763607211cccf0b15b0c15aec15ffc057e1990d10461a9e733528`
- `Kestrel-Setup-5.8.2.exe`: `fc71866a0d842ce5c600329e11a69b6796865d82ca0ae72d370acb2acd65d16e`
- `KestrelHost.exe`: `f502fa55e55b2d7907ae716a20c44260e50720167794b0edcee50cce0431ca65`
- `SHA256SUMS.txt`: all 11 listed assets verified (`BAD=0`), plus `SHA256SUMS.txt` itself for 12 published assets.

## Test & Verification Summary

| Check | Result | Notes |
| --- | --- | --- |
| `python -m unittest discover -q` (with `PYTHONPATH=build\deps240`) | **164/164 OK** | 139 existing + 22 from 5.8.1 + 3 new `ZipResumeTests` |
| Packaged `Kestrel-5.8.2.exe --self-test` | **142/142 OK** (exit 0) | Log: `%LOCALAPPDATA%\Kestrel\5.8.2\self-test.log` |
| Packaged `Kestrel-5.8.2.exe --smoke` | **PASS** (exit 0) | WebView2 startup, controls, settings, history charts; log: `%LOCALAPPDATA%\Kestrel\5.8.2\smoke.txt` |
| `regression_zip_resume.py` (new, disposable data) | **PASS** (exit 0) | Checkpoint mid-entry, repeated pause advances checkpoint, checkpoint resume with no prefix re-fetch or progress rollback, legacy partial prefix verified against archive, corrupt prefix discarded, monotonic `done` / `verified` |
| `regression_continue.py` | **PASS** (exit 0) | Partial preflight verify fetched only missing tail; complete preflight made 0 data range requests |
| `regression_handoff.py`, `regression_torrent.py`, `regression_pause_lock.py`, `regression_matrix.py`, `regression_universal.py` | **PASS** (exit 0) | `regression_universal.py`: 16/16 PASS including shared browser byte parity with bundled `5.2.5` |
| `regression_preview.py` | **PASS** (exit 0) | System Python + Playwright |
| `regression_native.cjs`, `regression_browser.cjs`, `regression_ownership.cjs`, `regression_selfheal.cjs`, `regression_popup_ui.cjs`, `regression_chromium.cjs`, `regression_update_dialog.cjs` | **PASS** (exit 0) | Harness unchanged for 5.8.2 |
| `regression_desktop_e2e.cjs`, `regression_brave_e2e.cjs` | **PASS** (exit 0) | Exact packaged `Kestrel-5.8.2.exe` with disposable profiles and fixture bytes; Brave e2e ran the unmodified harness, desktop e2e needed a 1.5 s wait for extension `onInstalled` before setting `mode:'review'` (same wait `regression_brave_e2e.cjs` already has; Chromium 1248 initializes `onInstalled` later than the original harness assumed) |

## Test harness environment prerequisites (5.8.2)

- `KESTREL_EXE` = full path to `Kestrel-5.8.2.exe`
- `KESTREL_VERSION` = `5.8.2`
- `KESTREL_PLAYWRIGHT` = `C:/Users/shree/AppData/Roaming/npm/node_modules/@playwright/mcp/node_modules/playwright`
- `KESTREL_FIXTURE_IP` = `192.168.0.103`
- `KESTREL_FIXTURE_ADAPTER` = `Wi-Fi`
- `PYTHONPATH` = `build\deps240` for Python regressions; system Python for `regression_preview.py`

## Active job preservation

- `3c8cef7f1cc5b07241944d8fcf6f014c` (`Game.Of.Thrones.S01.1080p.x264...zip`): `Paused`, `done = verified = verified_prefix = 5085014347`, E01–E04 CRC-valid complete, E05 partial `342884352` bytes intact at `12:23:09`, no resume checkpoint file yet (legacy prefix verification path applies on resume). No user job bytes were touched by tests.

## Coverage Gaps

- Real simultaneous dual-adapter aggregation (~500 MB authorized public torrent).
- Signed Chrome Web Store listing and store IDs (Phase D deferred).
- Authenticated GET/POST/blob/download replay.
- Interactive downloads permission grant/revocation and real browser restart/upgrade during handoff.
- 24h+ soak and a live manual click of the installed **Check for updates** when a newer release exists (on 5.8.2 this click was exercised and returned "You have the latest release."; availability/digest verification was exercised against the live GitHub API from the 5.8.1 updater).
- Signed desktop builds (unsigned).

## Post-install verification (this PC)

- Installed `Kestrel-Setup-5.8.2.exe` silently (exit 0); `HKCU\Software\Kestrel\Launcher` = `C:\Users\shree\AppData\Local\Programs\Kestrel\5.8.2\Kestrel-5.8.2.exe` with SHA-256 `756d7f3da12763607211cccf0b15b0c15aec15ffc057e1990d10461a9e733528`.
- Installed exe `--smoke` PASS, `--self-test` 142/142 OK, `regression_universal.py` 16/16 PASS (shared Browser `5.2.5.0` byte-identical to bundled).
- Live installed **Check for updates** button: "You have the latest release."; 5.8.1 updater against live GitHub: found `5.8.2`, downloaded `Kestrel-Setup-5.8.2.exe` and verified published size `31021070` and SHA-256 `fc71866a...`.
- Uninstalled `5.8.1` via its registered uninstaller (exit 0, "Removed all? Yes"; required temporarily closing the running 5.8.2 instance because both releases share `AppMutex=Local\Kestrel_4_0_0`). `5.8.0` has no registered uninstaller and remains as an unregistered folder. Only `5.8.2` is registered; queue, preferences (`42F312...`), startup preference, and shared extension remain intact.
- Live installed 5.8.2 listens on `127.0.0.1:49371` and shows the paused job with `done = verified = 5085014347`.
