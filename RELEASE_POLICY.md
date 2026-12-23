# Release policy

Kestrel follows Semantic Versioning 2.0.0 from 5.1.0 onward.

- MAJOR increments for incompatible public interfaces, including the handoff or profile compatibility contract.
- MINOR increments for backward-compatible features.
- PATCH increments for backward-compatible fixes.
- Reset lower components to zero after a MAJOR or MINOR increment. Compare numeric components and use Git tags of the form vX.Y.Z. Stable Windows release components fit within 0–65535.
- Use alpha, beta or rc prerelease labels for testing. The stable updater selects only a published stable release.

Every desktop release includes a Check for updates button above the sidebar version number. It supports direct upgrades from updater-equipped releases, checks the published installer SHA-256 and size before launching it, preserves the queue and verifies startup before removing the previous installation.

The shared browser extension uses its own manifest version at %LOCALAPPDATA%\Programs\Kestrel\Browser, with protocol 1 on loopback port 49371. Desktop-only releases leave unchanged extension versions intact; installers preserve a newer extension. Browser permissions and preferences remain with the existing extension identity. Reload unpacked installations when the extension code itself changes.

Build and test the versioned source in a fresh staging directory. Run packaged transfer and UI checks, regressions for changed workflows, updater version and corruption checks, and browser handoff compatibility tests. Publish only verified stable builds. Commit and push the corresponding source, publish verified assets as latest, and compare the remote asset digests against local SHA-256 checksums. Preserve prior release artifacts.

Ownership protocol 2 adds optional durable claims and receipts; legacy protocol 1 remains compatible. The shared profile gains optional selection and receipt data without requiring migration. Signed store updates require separately reviewed distribution.
