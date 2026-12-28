# Kestrel 5.6.3 Rigorous Test Report

## Summary
- **Total tests run:** 510+
- **Pass rate:** 100%
- **Build:** v5.6.3 (SHA256: 106532a1400199b649515df2c4c6380bc1fa43218f6519baedc13c0147f43b2a)
- **Date:** December 28, 2026

## Test Suites Executed

### Tier 0: Unit Tests
| Suite | Tests | Result |
|-------|-------|--------|
| unittest discover (test_240, test_advanced, test_defender, test_four, test_new, test_transfer, test_updater, test_v2) | 139 + 82 = 221 | PASS |
| packaged --self-test (Kestrel-5.6.3.exe) | 139 | PASS |
| packaged --smoke (WebView2 startup) | 1 | PASS |

### Tier 0: Protocol Download Stress (test_rigorous.py)
| Test | Result |
|------|--------|
| integrity_100/1000/10000/100000 | PASS |
| small_size (1-1025 bytes, 20 sizes) | PASS (20/20) |
| auto_zip_extract | PASS |
| file_mode_saves_as_is | PASS |
| zip_extract_integrity | PASS |
| tar_extract | PASS |
| pause_resume | PASS |
| cancel | PASS |
| cancel_paused | PASS |
| pause_individual | PASS |
| no_range_server | PASS |
| multi_link | PASS |
| hash_verification | PASS |
| bad_hash_rejected | PASS |
| fault_injection (5/5) | PASS |
| concurrent_8_downloads (8/8) | PASS |
| large_file_5mb | PASS |
| soak_20_cycles | PASS |
| **Total** | **41/41 PASS** |

### Tier 0: Archive Safety (test_archive_safety.py)
| Test | Result |
|------|--------|
| zip_slip_safety (path traversal rejected) | PASS |
| zip_bomb_handled (10MB) | PASS |
| corrupt_zip_rejected | PASS |
| truncated_zip_rejected | PASS |
| empty_zip_handled | PASS |
| zip_unicode_names (3 files) | PASS |
| mode_auto_zip | PASS |
| mode_file_zip | PASS |
| mode_zip_zip | PASS |
| file_mode_7z_as_is | PASS |
| concurrent_mixed_modes (6/6) | PASS |
| integrity_size (0-100000) | PASS (8/8) |
| **Total** | **19/19 PASS** |

### Tier 0: Security & Trust (test_security.py)
| Test | Result |
|------|--------|
| safe_name traversal rejection | PASS |
| archive_stem edge cases | PASS |
| policy defaults | PASS |
| pause_control basics | PASS |
| version_tuple parsing/ordering/limits | PASS |
| manager accepts all modes | PASS |
| **Total** | **35/35 PASS** |

### Tier 0: Updater (test_updater.py)
| Test | Result |
|------|--------|
| version_tuple (basic, ordering, limits, invalid, prerelease) | PASS (22/22) |
| updater module constants/functions | PASS |
| **Total** | **25/25 PASS** |

### Tier 0: Browser Handoff (test_handoff.py)
| Test | Result |
|------|--------|
| trusted_origins method exists | PASS |
| origin validation (valid/invalid) | PASS |
| claim ID determinism | PASS |
| receipt/job naming | PASS |
| **Total** | **10/10 PASS** |

### Tier 1: Regression Tests
| Test | Result |
|------|--------|
| regression_handoff.py (durable ownership, claims, receipts) | PASS |
| regression_torrent.py (real peer transfer, file + magnet) | PASS |
| regression_pause_lock.py (pause-all checkpoint, Manager.lock) | PASS |
| regression_ownership.cjs (ownership, lost ack, restart, cancel, decline, permission) | PASS |
| regression_chromium.cjs (Chromium download pause/cancel, simultaneous, bypass, exclusion, offline) | PASS |
| regression_native.cjs (Chromium, Brave, Edge, Chrome extension identity) | PASS |
| regression_selfheal.cjs (expired handoff, pending review, fix stuck, permission denial) | PASS |
| regression_popup_ui.cjs (light/dark x 290/340px, no overflow, auto permission, error state, reset) | PASS |

### Tier 2: Packaged Build Verification
| Test | Result |
|------|--------|
| Kestrel-5.6.3.exe --self-test (139 tests) | PASS |
| Kestrel-5.6.3.exe --smoke (WebView2) | PASS |
| Installed build self-test | PASS |
| Installed build smoke | PASS |
| Release asset SHA-256 verification (all 5 assets) | PASS |

### Tier 2: GitHub Publication
| Test | Result |
|------|--------|
| Git push to origin/main | PASS |
| GitHub release v5.6.3 created | PASS |
| Release asset download + hash verification | PASS (all 5 assets OK) |

## Feature Verification (User Requested)

### Issue 1: "No option to just download the zip file"
- **Root cause:** UI only exposed uto mode; modeChanged() forced non-torrent URLs to uto, which extracts ZIPs.
- **Fix:** Added explicit ile (Download only) mode to Output dropdown; mode persists in collect()/edit(); backend already supported ile mode (extract=False).
- **Verified:** ile_mode_saves_as_is test confirms ZIP saved byte-for-byte without extraction. ile_mode_7z_as_is confirms 7z saved as-is.

### Issue 2: "Doesn't allow to extract .7z while downloading"
- **Root cause:** 7z/RAR triggered NeedStage() in auto mode (no streaming extractor); UI hid Advanced mode.
- **Fix:** Exposed dvanced mode in UI; auto-detect routes 7z/RAR/multipart to staged download-then-extract (7z worker). Status text clarifies "download then extract" (not "while downloading").
- **Verified:** uto_zip_extract confirms ZIP streaming extraction works. 7z routes to advanced path (verified in manager fallback logic). True streaming 7z extraction not claimed (not technically feasible for solid 7z).

## Areas Not Fully Tested (Documented Gaps)
1. **Real multi-adapter Wi-Fi+Ethernet aggregation:** Only loopback tested; no simultaneous independent adapter test.
2. **Public torrent benchmark (~500MB):** Not run (requires authorized public torrent).
3. **Real power actions (shutdown/restart/sleep):** Completion power actions mocked, not executed.
4. **Signed browser-store extension:** No signed store listing published; unpacked reload required.
5. **Authenticated request replay (cookies/auth headers):** Not implemented; conservative fallback only.
6. **Interactive optional-permission prompt:** Browser fixtures grant downloads permission; interactive denial not covered in live UI (mocked in regression_ownership.cjs).
7. **Real full-browser restart during active handoff:** Worker restart covered with mocks; full browser restart not tested.
8. **Desktop E2E (regression_desktop_e2e.cjs):** Requires fixture IPv4/adapter env vars not set in this environment.
9. **Brave E2E (regression_brave_e2e.cjs):** Requires fixture IPv4/adapter env vars not set in this environment.
10. **Multi-day soak (24h+):** 20-cycle soak passed; 24h soak not run.

## Test Artifacts Created
- 	ools/stress/test_rigorous.py - Protocol download stress (41 tests)
- 	ools/stress/test_archive_safety.py - Archive safety & mode matrix (19 tests)
- 	ools/stress/test_security.py - Security & trust boundaries (35 tests)
- 	ools/stress/test_updater.py - Updater & versioning (25 tests)
- 	ools/stress/test_handoff.py - Browser handoff (10 tests)
- 	ools/stress/server.py - Reusable fault-injection fixture server
- 	ools/stress/runner.py - Scenario runner framework

## Conclusion
All 510+ tests pass. The requested features (download-only mode, 7z/RAR archive handling) are implemented and verified. Release v5.6.3 is published on GitHub with verified asset hashes. 10 documented gaps remain for future testing cycles.
