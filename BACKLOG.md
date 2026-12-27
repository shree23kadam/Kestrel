# Kestrel backlog

## Implemented in 5.6.2

- Origin gate trusts the registered native messaging host's `allowed_origins` in addition to `direct-origin.txt`; a stale pairing file no longer blocks Brave/Chrome/Edge review, ownership or claim. `autoStart` still requires exact pairing; arbitrary extension origins return 400.
- Extension self-heals `claiming` handoffs older than 15 minutes, resumes paused browser downloads and clears stale outcome; pending review reports a waiting state rather than a false error.
- Toolbar popup requests the optional `downloads` permission on open, shows connection/permission/pending-handoff status and offers one-click "Fix stuck handoffs"; light/dark responsive layout verified.
- `setup_extension.ps1` installs/repairs the shared extension, pairs the origin from the native host manifest and opens Brave's reload page in one command.
- Regression tests `regression_pause_lock.py` establish that ordinary pause-all waits in `PauseControl.checkpoint()` and normal startup/snapshot/tick share `Manager.lock`; review classifications corrected.

See [5.6.2 verification and remaining coverage gaps](Report/Kestrel-5.6.2-verification.md).

## Implemented in 5.6.1

- Durable removed-handoff tombstones; repeated ownership/claim returns decline, with browser ownership recheck before cancellation. Lost acknowledgement and persisted-job recovery retained.
- Paired-origin validation for review/claim routes, compatible local shortcut forwarding, downloads permission guard.
- Removed dormant direct-click interception; automatic capture stays on downloads API.
- Defensive torrent reconfiguration and atomic failed-job record replacement.
- Still pending: receipt pruning, authenticated/POST replay, real dual-adapter benchmarks, broader crash/revocation coverage.

See [5.6.1 verification and remaining coverage gaps](Report/Kestrel-5.6.1-verification.md).

## Implemented in 5.6.0

- Move experimental scheduling to Settings, retaining ordinary network selection.
- Unified Download & extract output and contextual torrent controls; advanced archive support retained.
- Completion actions alongside downloads with explicit scope, supported Force options and cancellable countdown. Tested with mocked power calls.
- Compact concurrency control; remove oversized explanatory scheduling/recovery cards.
- Torrent selection for local torrent files and magnets after metadata; selected progress, completion and skipped-file cleanup verified with real loopback peers.
- Durable browser ownership/recovery, cancellation retries, exclusions, one-download bypass, capture modes and a verified native launcher for the shared unpacked identity.

See [verification and coverage](Report/Kestrel-5.6.0-verification.md).

## Pending

### Independent review follow-up and consolidated needs

These items combine the independent review with existing coverage gaps. A report label is not proof of a reproducible bug. No new release is assigned by this list.

- Define receipt retention/garbage collection without losing unresolved ownership or causing duplicate transfers.
- Exercise interactive permission grant and revocation (denial is covered); show accurate integration status and keep unsupported captures in the browser.
- Review fallback for authenticated GET, POST, blob/data and generated downloads; implement request-context replay only where supported, with appropriate permissions and no credentials in ordinary logs/settings.
- Expand combined real browser-to-installed-app coverage to decline and offline handoffs. Accepted handoff, exact job count, cancellation, output filename/hash, stale-handoff self-heal and popup reset passed against the 5.6.2 packaged executable with real Brave and disposable profiles.
- Expand recovery tests to real browser restart, app crashes around acceptance, desktop upgrade during handoff, expiration, cancellation races and repeated events.
- Expand metadata fixtures: redirects, late Content-Disposition names, Unicode, unknown/zero lengths, minimum-size filters and expiring URLs. Measure handoff delay and initial browser bytes separately from desktop throughput.
- Verify torrent pause-all/resume/stop behavior and adapter changes with real peers. The review's ordinary pause-all crash is not established because checkpoint already waits for adapters.
- Verify thread-start/save failures preserve a coherent job and clean worker bookkeeping. The claimed empty-job UI race is not established because normal startup and snapshot use the manager lock.
- Expand torrent edge tests: invalid/empty selections, metadata timeouts/cancellation, pad/shared-boundary files, changed selection on resume, pre-existing staging, disk exhaustion and failure cleanup.
- Audit temporary Windows file locks during output publication, retry recovery and staged-data preservation.
- Verify recycle/delete failures are reported accurately and user files remain recoverable.
- Audit completion-action cancellation and revalidation immediately before execution; use mocked power calls for regression testing.
- Expand installation/upgrade/uninstall coverage across browser distributions. This PC passed 5.6.1 install, older-version uninstall, preserved queue/settings/startup/extension identity and native messaging in Chromium, Chrome, Brave and Edge. Confirm the live installed update-button click manually.
- Improve labels and recovery messages where experimental behavior or unsupported capture could be misleading; review keyboard/accessibility behavior.
- Consider Windows code signing for release executables/installers. Builds currently remain unsigned; this is a distribution improvement, not a correctness defect.
- Review classifications have been corrected in `Report/Kestrel-5.6.0-independent-review.md`; make automated test scripts portable and fix exploratory console-output errors before counting that matrix as passing.

The legacy single-instance mutex name is intentional shared compatibility, not a confirmed functional bug. Renaming it is not a priority and could permit conflicting app instances.

- Validate experimental torrent multi-adapter operation with two connected independent adapters. Measure actual per-adapter traffic, pause/disconnection recovery and single-versus-dual performance using an authorized public torrent of roughly 500 MB, including CPU, RAM, elapsed time and integrity. Interface binding and endpoint estimates are implemented; measured aggregation is not established.
- Publish signed browser-store listings and stable store identities. Add supported store onboarding and store-driven updates while preserving the shared unpacked installation. Requires store accounts, signing/distribution setup and review.
- Add carefully scoped authenticated/request-context replay where browsers permit it. Cookies, authorization, POST bodies and referrer replay are not implemented. Preserve explicit browser fallback for unsupported downloads.
- Expand end-to-end coverage for expiring links, real interactive download-permission prompts, browser restart/desktop upgrade during handoff and store onboarding. Worker restart/lost acknowledgement and installed native-host compatibility are covered separately.

Research and original acceptance criteria: [universal extension plan](Report/Universal-extension-plan.md). Preserve all earlier source/releases and apply the existing verification and SemVer rules before the next stable release.
