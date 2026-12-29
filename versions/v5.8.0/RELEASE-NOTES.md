# Kestrel 5.8.0

Queue-compatible with 4.0.0 / 5.x (no profile migration required). Shared browser extension remains at 5.2.4 (`chrome-extension://hfkdpflagbeleengbepeocphilpoagdp`). Desktop builds are unsigned.

## What changed
- **Hot-add-safe connection management:** Classified adapter diff in `manager.py::_scan()` ensures adding a new adapter never stops active downloads, same-name IP/gateway changes refresh routes without stopping, and genuine required-link loss is debounced (2 scans / ≥ 6 s). `change_link()` adds warm-up grace and a clear message when `control.remote` is unavailable; `start()` is resume-aware.
- **Preflight "Checking existing data":** `VerifyPlan` verifies `.kestrel-<id>/output` in 2 MiB chunks before any HTTP range request, salvages valid prefixes and sparse verified islands, skips verified ranges in `write_ranges()`, adds per-entry extraction receipts in `advanced.py`, and surfaces `verify` phase progress for torrents (`native240.py`) and the dashboard (`index.html`). Adopting a matching pre-existing destination file requires explicit per-download consent.
- **Update reminder popup:** Added `update.html` and `UpdatePopup` matching `popup.html` styling, with **Update now**, **Remind later** (24 h), **Skip this version** (version-scoped), and **Close**, backed by `%LOCALAPPDATA%\Kestrel\4.0.0\update-reminder.json`. Manual **Check for updates** and the browser extension's **Update Kestrel** button now use this verified flow.
- **Browser capture repair:** Added **Install / repair capture** in Settings → Browser (`repair_browser_capture`), fixed empty-state **Set up browser capture** to open the Browser tab (`prefTab(2)`), and verified extension popup controls.
