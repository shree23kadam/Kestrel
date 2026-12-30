# Kestrel Release & Quality Rules

These rules are mandatory for every Kestrel build/release cycle. Do not break them unless the user explicitly says so.

## Rule 1: Functional Testing After Every Build
- After creating any build (source or packaged), run at minimum:
  - `python -m unittest discover` (all source unit tests must pass)
  - Packaged `--self-test` (139 tests, exit code 0)
  - Packaged `--smoke` (WebView2 startup, exit code 0)
  - Relevant regression tests for changed areas (transfer, handoff, ownership, browser, native)
- If any test fails, do NOT proceed to release/install/publish. Fix first, rerun.
- Document test results in the verification report.

## Rule 2: Install Latest, Uninstall Prior (On This PC)
- After a verified build is complete, install the new version using the registered installer.
- Verify the new app starts and `/status` returns the correct version.
- Uninstall all older installed Kestrel versions using their registered uninstallers.
- Preserve the active queue (`%LOCALAPPDATA%\Kestrel\4.0.0`), settings, startup preference, and shared extension.
- Verify only the newest version remains registered in Programs and Features.

## Rule 3: GitHub Publication (Same Manner as ChatGPT)
- For every verified release:
  1. Copy versioned source to `github\Kestrel\versions\vX.Y.Z\`
  2. Update `github\Kestrel\README.md` with new version info
  3. Update `github\Kestrel\BACKLOG.md` with implemented items
  4. Commit: `git add ... && git commit -m "Release X.Y.Z: <summary>"`
  5. Push: `git push origin main`
  6. Create git tag: `git tag vX.Y.Z && git push origin vX.Y.Z`
  7. Create GitHub release with all assets (exe, setup, licenses, source zip, SHA256SUMS, THIRD_PARTY, Send-to-Kestrel zip)
  8. Verify remote tag exists and asset hashes match SHA256SUMS.txt
- Never publish unverified builds. Never replace existing release assets.
- Missing builds (built locally but not published) must be published using this same process.
- GitHub repo: https://github.com/shree23kadam/Kestrel

## Rule 4: Quality Standard
- The app must be good, flawless, and perfect every single time.
- No known regressions may ship. All existing tests must pass before release.
- No false claims about capabilities (e.g., don't claim streaming 7z extraction if it's staged).
- Every release must include a working Check for updates button.
- Shared browser extension identity and contract (127.0.0.1:49371) must be preserved.
- Queue data and user settings must be preserved across upgrades.
- Builds must be unsigned-aware: document that builds are unsigned.

## Rule 5: No Silent Feature Regression
- No release may ship with a feature that worked in the immediately preceding released version removed, disabled, or silently degraded, unless the removal is explicitly listed in the release notes, approved by the user, and has a migration/deprecation path.
- Every release must include a FEATURES.md diff against the prior release. Any line removed from the feature inventory must be justified and approved.
- Removals require an explicit feature-removal tag in the commit message and user sign-off.
- Regression test count must not decrease between releases. A drop in test count is a release blocker.
- Before any commit that removes lines from transfer.py, index.html, popup.html, desktop.py, or manager.py, the diff must be reviewed against the feature inventory. Silent deletions are blocked.
- Keep the previous installer in releases/ for one-step rollback.

## Enforcement
- These rules are mandatory. Do not break them unless the user explicitly says so.
- If a rule cannot be followed (e.g., no network, no auth), report the blocker and wait for user instruction.
- Always verify before claiming completion.
