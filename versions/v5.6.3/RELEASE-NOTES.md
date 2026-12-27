# Kestrel 5.6.3

## What changed
- Added explicit output modes: **Auto detect**, **Download only (save file as-is)**, **Advanced archive (ZIP / 7z / RAR / multipart)**, plus explicit ZIP/TAR extract modes.
- Fixed ZIP downloads being forced through extraction: choosing **Download only** saves the original archive/file without unpacking.
- Fixed 7z/RAR handling: archives detected as 7z/RAR/multipart/compressed containers route to the staged advanced extraction path (download, then extract) instead of being mishandled by the stream-extract path. (True streaming 7z extraction is not claimed.)
- Kept browser extension version unchanged (5.2.3) and preserved the shared extension identity/contract.

# Kestrel 5.6.2 (previous)

Patch to 5.6.1; shared 4.0.0 profile, queue and browser ownership protocol remain compatible. Extension version 5.2.3.

- Origin gate now trusts the registered native messaging host's `allowed_origins` in addition to `direct-origin.txt`, so a stale pairing file can no longer block review, ownership or claim requests from the installed extension. Automatic capture (`autoStart`) still requires an exact origin match in `direct-origin.txt`, and arbitrary extension origins remain rejected.
- Stuck `claiming` handoffs no longer linger on a false error: the extension expires handoffs older than 15 minutes, resumes the browser copy and clears the stale outcome. A pending review ends in a clear "Waiting for your decision" status instead of an error.
- One-click "Fix stuck handoffs" in the toolbar popup clears every pending handoff and resumes paused browser downloads without DevTools.
- The extension requests the optional `downloads` permission automatically when its popup opens and shows connection, permission, pending-handoff count and toast-style outcome status in a light/dark responsive popup.
- `setup_extension.ps1` installs/repairs the shared version-independent extension, writes the paired origin from the native host manifest and opens Brave's reload page in one command.
- Retains 5.6.1 fixes: durable removed receipts on `remove`, atomic replacement of failed job records, direct handoff dispatch, remove-then-reclaim recovery and lost-acknowledgement recovery.

Verification results are recorded in Report/Kestrel-5.6.2-verification.md after packaging.

Limits: receipts are retained without automatic pruning. Authenticated GET/POST request context is not replayed; HTTP URL filtering cannot identify all such downloads. Real dual-adapter aggregation and benchmark remain unverified. Browser-store automatic extension updates require a separately signed store listing. Unpacked extension users reload the existing shared folder once after an extension version change. Existing published 5.6.0 and 5.6.1 remain unchanged.
