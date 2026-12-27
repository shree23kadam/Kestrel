# Kestrel review handoff

Paste the following into the next AI chat:

---

Review **Kestrel 5.6.0** independently. Rate the product and check for bugs. Treat previous success claims as evidence to verify, not conclusions to inherit. I want a candid assessment with reproducible findings, not marketing praise.

## Workspace and release

- Windows PowerShell workspace: `C:\Users\shree\OneDrive\Documents\ChatGPT\Projects\Kestrel`
- Current source: `versions/v5.6.0`
- Public working clone: `github/Kestrel`
- Latest published release: https://github.com/shree23kadam/Kestrel/releases/tag/v5.6.0
- Release commit: `8ede5d4a0c214f534fbf2e5948f1bb0bb40eb4f5`
- Release assets and checksums: `releases/v5.6.0`
- Installed executable: `%LOCALAPPDATA%\Programs\Kestrel\5.6.0\Kestrel-5.6.0.exe`
- Shared extension: `%LOCALAPPDATA%\Programs\Kestrel\Browser`, version **5.2.1**.
- Shared user queue/settings: `%LOCALAPPDATA%\Kestrel\4.0.0`. This is real user data; use disposable fixtures/profiles for review.
- Installed native host manifest: `%LOCALAPPDATA%\Programs\Kestrel\Native\com.kestrel.launcher.json`.

Read the workspace and project `AGENTS.md`, `BACKLOG.md`, and `Report/Kestrel-5.6.0-verification.md` first. Follow the local knowledge helper instructions where useful, but verify memory against source. The public clone also has `BUILDING.md` and `VERIFICATION-5.6.0.md`.

## What changed

- Local torrent and magnet metadata preview, file selection/priorities, selected-byte progress/completion, selection-specific resume identity and skipped-output cleanup.
- Experimental torrent interface binding, adapter pause/reconfiguration and endpoint-based traffic estimates.
- Durable browser ownership IDs/receipts, idempotent claims, recovery after lost acknowledgement or worker restart, cancellation retry, exclusions, one-download bypass and offline/decline fallback.
- Native launcher verifies the registered app digest and detaches desktop launch from its messaging pipe. Shared extension identity is preserved across upgrades.
- Unified Download & extract UI, contextual torrent controls, compact concurrency, completion actions and experimental scheduling in Settings.

## Review priorities

1. **Data safety and integrity:** corrupt or incomplete output, unsafe paths, selection cleanup deleting useful files, shared torrent boundary pieces, pre-existing skipped content, disk space, retries, resume and cancellation races.
2. **Browser ownership:** ensure browser cancellation happens only after durable desktop acceptance; check lost replies, restart, expiration, duplicate claims, concurrent downloads, bypass consumption and cancellation failure. Look for situations where both copies disappear or both continue unexpectedly.
3. **Trust boundaries:** inspect loopback origin checks, claim/receipt validation, native host commands and executable verification, redirects, untrusted filenames/metadata and archive extraction.
4. **Torrent behavior:** local versus magnet selection, pad files, zero selections, incomplete metadata, completion conditions, adapter changes and resume compatibility. Distinguish configuration from demonstrated network aggregation.
5. **Updates and installation:** numeric versions, direct upgrades, prerelease/downgrade rejection, installer digest/size verification, profile preservation, native registration and shared extension behavior.
6. **Product usability:** discoverability, default choices, status accuracy, error recovery, accessibility and clarity of experimental or unsupported behavior.

Useful source entry points: `native240.py`, `manager.py`, `desktop.py`, `transfer.py`, `advanced.py`, `defender.py`, `updater.py`, `Launcher.cs`, `setup.iss`, `index.html`, `popup.html`, and `Browser/send.js`, `click.js`, `domains.js`, `popup.js`, `manifest.json`.

## Existing evidence and test entry points

- Exact packaged executable passed **139 automated tests**. Run it with `--self-test`; results go to `%LOCALAPPDATA%\Kestrel\5.6.0\self-test.log`.
- Installed `--smoke` passed WebView2 startup and controls using a separate smoke manager. Output: `%LOCALAPPDATA%\Kestrel\5.6.0\smoke.txt`. Check fresh timestamps and exit codes.
- `regression_torrent.py`: real loopback seeder, local torrent and magnet metadata, selected bytes and skipped-output checks.
- `regression_handoff.py`: desktop HTTP claims, delayed acceptance/decline, persistent receipts and recovery.
- `regression_ownership.cjs`: worker mocks for normal ownership, lost acknowledgement/restart, decline and cancellation retry.
- `regression_chromium.cjs`: real Chromium/Chrome/Brave/Edge disposable profiles, temporary extension copy and fixture receiver. Tests actual pause/cancel, concurrency, bypass, exclusion and offline fallback. Inspect its browser/environment options before running.
- `regression_native.cjs`: separately checks the installed extension identity and registered native host in all four browsers.
- Python build environment: `.build-env\Scripts\python.exe`; native dependency directory: `build/deps240`. Consult `BUILDING.md` and scripts for environment requirements.
- `regression_matrix.py` is exploratory; Windows-console Unicode printing errors mean it is **not** a fully passing additional suite.
- Published asset digests/sizes were verified; 76 prior executable hashes were unchanged. Only 5.6.0 remains registered as installed; startup remains enabled for it.

Read scripts before execution. Check test isolation and external dependencies. A fixture receiver plus a separate native-host test does not establish a single end-to-end browser-to-installed-app acceptance flow.

## Known gaps — do not mistake these for completed features

- No signed browser-store listings, store onboarding or store-driven updates. Unpacked users reload once after extension changes.
- No cookie, authorization-header, referrer or POST-body replay. Authenticated, blob/data and browser-generated downloads need browser handling. Verify whether fallback is sufficiently conservative.
- Only Ethernet was connected during verification. Simultaneous independent Wi-Fi/Ethernet torrent traffic, disconnection recovery and an approximately 500 MB public-torrent CPU/RAM/speed comparison remain unverified. Traffic estimates do not prove actual per-adapter byte accounting or aggregation.
- Browser fixtures temporarily grant downloads permission in their manifest; the interactive optional-permission prompt was not covered.
- Real full-browser restart or desktop upgrade during an active handoff and expiring-link coverage remain incomplete. Worker restart was covered with mocks.
- Completion power actions were mocked; no real shutdown, restart or sleep was executed.
- Builds are unsigned.

## Boundaries

This task authorizes review and isolated tests. Do not publish, update release assets, alter real user jobs, uninstall software, change normal browser profiles or execute actual power actions. Preserve published source and binaries. Report proposed fixes; any later implementation must follow the project's versioning and release rules. Use generated/local or explicitly authorized download data.

## Deliverable

Write a concise review, with **bugs first**, ordered by severity. For each finding give:

- Severity and user impact.
- Exact source file/line or tested build.
- Reproduction steps and expected versus actual behavior.
- Evidence and confidence; distinguish confirmed bugs, suspected risks and coverage gaps.
- A practical fix direction and meaningful regression check.

Then rate Kestrel out of 10 for correctness/reliability, data safety, browser integration, torrent support, usability and release readiness. Explain each rating briefly and state what was actually tested. Give an overall rating with reasons, the top five next actions, and any limitations that prevent a firm conclusion. Do not claim a complete security audit or call untested behavior verified.

Save the review under `Report/` and link it in your response.
