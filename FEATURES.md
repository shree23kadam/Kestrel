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
- Force archive type via checkbox + dropdown (ZIP/TAR/RAR/7Z/TAR.GZ/TGZ/GZ/TAR.XZ/TXZ/TAR.BZ2/TBZ2/TAR.ZST/TZST)
- ZIP preview & select files (inspectZip → showFiles → selection)
- Torrent file selection (torrentPreview)
- File selection in download-accept popup (compact tree)
- Archive file listing via Worker.exe list (SharpCompress) for non-ZIP/TAR formats
- Generic fallback message for unrecognized/failed archive previews (supersedes 5.8.5 unsupported-format message for 7z/RAR/compressed TAR; user-approved Rule 5)
- RAR4/RAR5 magic detection at offset 0, header-name extraction, traversal/unsafe-name rejection, header-encryption clear error
- Best-effort extract-while-downloading for eligible RAR/7z/tar.* jobs (safe fallback to staged download-then-extract)

## Output modes
- Autodetect and extract (default)
- Download only — save file as-is
- Advanced archive
- Force archive type checkbox + dropdown (ZIP/TAR/RAR/7Z/TAR.GZ/TGZ/GZ/TAR.XZ/TXZ/TAR.BZ2/TBZ2/TAR.ZST/TZST)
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
