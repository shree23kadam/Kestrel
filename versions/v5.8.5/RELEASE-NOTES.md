# Kestrel 5.8.5

Patch to 5.8.4 (queue-compatible with 4.0.0 / 5.x, no profile migration; desktop builds are unsigned). Shared browser extension remains at 5.2.5 (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`).

## What changed
- **UI rendering fix:** Removed an extra closing parenthesis in `index.html` (card verify/progress bar expression) that caused a JavaScript `SyntaxError` and blank/broken UI in `5.8.4`.
- **Verified WebView2 startup:** Built and verified with packaged `--self-test` and `--smoke` (WebView2 rendering + JS checks).

# Kestrel 5.8.4 (previous)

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
