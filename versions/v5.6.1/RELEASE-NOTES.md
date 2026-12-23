# Kestrel 5.6.1

Patch to 5.6.0; shared profile and browser ownership protocol remain compatible. Extension version 5.2.2.

- Removing an accepted handoff writes a durable removed receipt. Ownership and repeated claims return a decline instead of stale acceptance or a new transfer. Lost-acknowledgement and persisted-job recovery remain supported.
- The extension rechecks ownership before cancellation and resumes its copy if removal is reported. Concurrent removal after the final check is not an atomic cross-process transaction.
- Pairing applies to review/pending/capture/claim/ownership routes. Local shortcut forwarding uses the paired origin. Status remains available for integration discovery.
- Missing downloads permission is handled explicitly. Dormant click interception has been removed; capture uses browser downloads and explicit context-menu review.
- Defensive empty-adapter torrent reconfiguration and atomic replacement of thread-start failure records.
- Installer shortcut registration now uses the correct patch version.

Verification results are recorded in Report/Kestrel-5.6.1-verification.md after packaging.

Limits: receipts are retained without automatic pruning. Authenticated GET/POST request context is not replayed; HTTP URL filtering cannot identify all such downloads. Real dual-adapter aggregation and benchmark remain unverified. Browser-store publication requires signing and store access. Unpacked extension users may reload the existing shared folder once. Existing published 5.6.0 remains unchanged.
