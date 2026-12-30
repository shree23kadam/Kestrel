# Kestrel Feature Inventory (baseline: v5.8.3)

This file is the feature baseline for Rule 5 (no silent feature regression).
Every release must diff against this file and list any removals for approval.

## Core download engine
- Streaming download with multiple adapters (connections)
- Range requests with resume/checkpoint
- Auto-retry on failure, failover between adapters
- Rate limiting (per-job MiB/s cap)
- Scheduled downloads (start at local time)
- Pause/resume/save for later
- Cancel with partial data preservation

## Archive handling
- Auto-detect and extract archives (ZIP, TAR, 7z, RAR, multipart)
- Download only (save file as-is, no extraction) — mode: file
- Advanced archive (stage then extract, passwords, multi-part, strict Defender scan)
- Force archive type (ZIP/TAR) via checkbox
- ZIP preview & select files (inspectZip → showFiles → selection)
- Torrent file selection (torrentPreview)
- File selection in download-accept popup (compact tree)
- Unsupported format fallback message (7z/RAR/compressed TAR)

## Output modes
- Autodetect and extract (default)
- Download only — save file as-is
- Advanced archive
- Force archive type checkbox (ZIP/TAR)
- Torrent (hidden, auto when .torrent/magnet loaded)

## Verification & resume
- Verify & continue (re-check existing data, resume from checkpoint)
- Verify on Complete jobs (re-check integrity)
- STORE entry resume via bounded sample verification (head/middle/tail)
- Compressed entry resume via prefix verification
- Final full-entry CRC enforcement
- Verification progress bar ("Verifying existing data: X/Y (Z%)")
- Monotonic progress (done/verified never rolls back on clean resume)

## Job management
- Queue, hold, resume, save for later
- Edit connections/limits mid-download
- Update link/password (replace)
- Remove with optional file deletion
- History view with selection
- After-completion actions (sleep/hibernate/shutdown/restart)
- Batch downloads (multiple URLs)

## Connections & networking
- Adapter discovery and refresh
- Custom lanes (per-adapter worker counts)
- Connection strategy (smart/max/saver/stable/failover/custom)
- Budget caps per adapter (MiB)
- Gateway sharing detection
- Native transport (HTTP/2, HTTP/3)
- Range transport selection

## Security & integrity
- Microsoft Defender integration (off/standard/strict)
- Skip scan option
- Strict integrity (require strong ETag or SHA-256)
- Expected SHA-256 verification
- Archive password (memory only)
- Safe ZIP extraction (no symlinks, no path traversal)

## Browser integration
- Browser capture popup (download accept dialog)
- Extension (shared, v5.2.5): chrome-extension://hfkdpflagbeleengbepeocphilpoagdp
- Native host: com.kestrel.launcher
- Loopback: 127.0.0.1:49371
- Handoff from browser to app
- "More options in app" escape hatch
- Capture preferences (mode, min size, skip domains)
- Recover stuck handoffs

## UI
- Dashboard (network speed, connections, CPU/RAM/disk)
- Job cards with progress bars, sparklines, ETAs
- Dark mode
- Responsive layout
- Toast notifications
- Profile management

## Persistence & data
- Queue persistence (%LOCALAPPDATA%\Kestrel\4.0.0)
- Settings persistence (folder, mode, strategy, protection)
- Resume state (ZIP resume JSON)
- Ledger (per-adapter allowances, daily/monthly counters)

## Updates
- Check for updates (GitHub releases)
- Update popup
- Auto-update download & install

## System integration
- Tray icon
- Startup preference
- Finish dialog (after completion actions)
- Clipboard monitoring (optional)
- Power management (sleep/hibernate/shutdown/restart)

## Universal extension contract (must be preserved)
- Shared browser: %LOCALAPPDATA%\Programs\Kestrel\Browser
- Extension ID: chrome-extension://hfkdpflagbeleengbepeocphilpoagdp
- Native host: com.kestrel.launcher
- Loopback: 127.0.0.1:49371
- Desktop updates must not require extension reinstall
