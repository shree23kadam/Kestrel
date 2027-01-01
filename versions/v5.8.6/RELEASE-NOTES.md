# Kestrel 5.8.6

Patch to 5.8.5 (queue-compatible with 4.0.0 / 5.x, no profile migration; desktop builds are unsigned). Shared browser extension remains at 5.2.5 (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`).

## What changed
- **Progress no longer drops to 0% on reconnect:** The `Written <done>/<total>` meter now stays visible during the `verify` phase alongside a separate verification meter, and the card states that download progress is preserved. Resume and `Verify & continue` use the saved checkpoint directly; a full byte-0 re-check remains available as **Full re-check** (and **Verify** on completed jobs), and is still enforced for expected SHA-256 jobs.
- **Fast same-process reconnect resume:** Kestrel caches the verified prefix digest in memory for the lifetime of the app when a checkpoint is fsync'd, so a disconnect/verify/reconnect inside the same session skips re-hashing gigabytes of already-saved data. `state.json` keeps the byte-0 rolling hash and block table unchanged, so cold starts and external file changes still perform a full corruption check.
- **Archive browsing and force-extract for all supported formats:** ZIP, TAR, RAR, 7Z, TAR.GZ/TGZ, GZ, TAR.XZ/TXZ, TAR.BZ2/TBZ2 and TAR.ZST/TZST can now be previewed and force-extracted with the same selection flow, via the expanded archive-type dropdown and the `Worker.exe list` command (SharpCompress) for non-ZIP/TAR formats. Staged extraction prunes unselected files.
- **Tests:** Added `test_fast_resume.py` (7 tests) and `test_archive_refinement.py` (6 tests). Source suite: 177/177 pass (with bundled libtorrent); packaged `--self-test`: 142/142 pass; `--smoke`: pass.

## FEATURES.md diff (vs 5.8.5)
- **Superseded (requires approval):** `- Unsupported format fallback message (7z/RAR/compressed TAR)` — those formats now support preview/file selection and force-extract instead of showing an unsupported-format message. The generic fallback message remains for unrecognized or failed previews.
- **Expanded, no removal:** `- Force archive type (ZIP/TAR) via checkbox` → checkbox + type dropdown now also offers RAR, 7Z, TAR.GZ/TGZ, GZ, TAR.XZ/TXZ, TAR.BZ2/TBZ2, TAR.ZST/TZST.
- **Added:** `+ In-process verified-prefix anchor for fast reconnect resume (cold starts and external edits still verify byte 0)`, `+ Written <done>/<total> meter kept visible during verify`, `+ Full re-check action (byte-0 verification)`, `+ Archive file listing via Worker.exe list (SharpCompress)`.
- **Unchanged:** `Verify & continue`, `Verify on Complete jobs`, `Verification progress bar`, `Monotonic progress`, `Streaming ZIP resume`, shared extension 5.2.5 contract, queue/settings preservation. Regression test count increased from 164 to 177.

# Kestrel 5.8.5 (previous)

Queue-compatible with 4.0.0 / 5.x (no profile migration required). Shared browser extension remains at 5.2.5 (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`). Desktop builds are unsigned.

## What changed
- **Streaming ZIP resume:** `Verify & continue` and Resume now keep completed ZIP entries and the CRC-verified prefix of the unfinished entry instead of truncating it and restarting from byte zero. Per-entry `{size, crc}` checkpoints are saved during extraction; legacy partial files without a checkpoint are validated against the decompressed archive prefix before continuing, and corrupt prefixes are discarded. Progress (`done` / `verified`) is monotonic across resume.

## What changed
- **Shared extension freshness:** `setup.iss` now detects equal-version content drift (missing or changed shared extension files) and refreshes the shared `Programs\Kestrel\Browser` folder, while never downgrading a newer extension. Fixes the 5.8.0 stale `popup.js` loophole that kept the **Update Kestrel** button opening GitHub releases instead of the styled `update.html` popup.
- **Test coverage:** `regression_universal.py` now asserts byte parity between the installed shared Browser folder and the bundled one (when present); `test_capture_repair.py` asserts stale files are overwritten.

# Kestrel 5.8.0

Queue-compatible with 4.0.0 / 5.x (no profile migration required). Shared browser extension remains at 5.2.4 (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`). Desktop builds are unsigned.

## What changed
- **Hot-add-safe connection management:** Classified adapter diff in `manager.py::_scan()` ensures adding a new adapter never stops active downloads, same-name IP/gateway changes refresh routes without stopping, and genuine required-link loss is debounced (2 scans / ≥ 6 s). `change_link()` adds warm-up grace and a clear message when `control.remote` is unavailable; `start()` is resume-aware.
- **Preflight "Checking existing data":** `VerifyPlan` verifies `.kestrel-<id>/output` in 2 MiB chunks before any HTTP range request, salvages valid prefixes and sparse verified islands, skips verified ranges in `write_ranges()`, adds per-entry extraction receipts in `advanced.py`, and surfaces `verify` phase progress for torrents (`native240.py`) and the dashboard (`index.html`). Adopting a matching pre-existing destination file requires explicit per-download consent.
- **Update reminder popup:** Added `update.html` and `UpdatePopup` matching `popup.html` styling, with **Update now**, **Remind later** (24 h), **Skip this version** (version-scoped), and **Close**, backed by `%LOCALAPPDATA%\Kestrel\4.0.0\update-reminder.json`. Manual **Check for updates** and the browser extension's **Update Kestrel** button now use this verified flow.
- **Browser capture repair:** Added **Install / repair capture** in Settings → Browser (`repair_browser_capture`), fixed empty-state **Set up browser capture** to open the Browser tab (`prefTab(2)`), and verified extension popup controls.
