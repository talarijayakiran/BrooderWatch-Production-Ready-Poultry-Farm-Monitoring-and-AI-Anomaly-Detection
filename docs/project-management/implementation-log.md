# BrooderWatch Implementation Log

This log tracks actual repository work, not planned functionality. Add entries only after the work occurs and validation evidence is available.

## Entries

| Date | Phase / step | Scope and outcome | Validation evidence | Status |
|---|---|---|---|---|
| 2026-12-17 | Phase 00, Step 00.2 | Added architecture, technology decision, engineering workflow, roadmap, coding standard, and project-management baseline documents plus the permanent Cursor project rule. No application code or runtime behavior was added. | Repository scope and documentation checks recorded in `test-results.md`. | Documentation complete; Phase 00 is not complete. |
| 2026-12-17 | Phase 00, Steps 00.2 audit and 00.3 proposal | Audited the named Phase 00.2 documents. Corrected the duplicate test-results row, clarified that owner approval—not proposal completion—closes the `opening_birds` decision, and updated the roadmap's stale Step 00.3 authorization status. Added a non-binding observation data-contract proposal and recorded its owner decisions. No application functionality was implemented. | Audit, document structure/link/scope checks, Mermaid validation availability, and Git status are recorded in `test-results.md`. | Proposal prepared for owner review; Phase 00.2 and Phase 00.3 are not accepted; dependent implementation remains blocked. |
| 2026-12-18 | Phase 07B | Connected accepted ingestion batches to verified farm/flock configuration, historical context, existing feature engineering and Isolation Forest inference, persisted run-scoped predictions, added farm-scoped APIs and frontend workflow, tests, and engineering documentation. Preserved the uncommitted Phase 07B-2 changes. No commit or push was made. | Full backend suite: 238 passed, 1 skipped; frontend build, lint, and 9 tests passed; `git diff --check` passed. Exact commands and scope are recorded in `test-results.md`. | Implementation complete; awaiting owner review and acceptance. Phase 07C not started. |
| 2026-12-18 | Phase 07B acceptance corrections | Added fail-closed layer-only prediction support, storage-root and configuration-subtree symlink containment, and strict persisted prediction artifact validation. Added regression coverage and clarified the broiler support boundary and frontend component-test limitation. No existing model, dataset, or synthetic configuration was changed. | Targeted backend suite: 79 passed, 2 symlink tests skipped on Windows; full backend suite: 262 passed, 3 skipped; frontend build, lint, and 9 tests passed. Exact commands and outputs are recorded in `test-results.md`. | Corrections implemented; awaiting final acceptance audit. Phase 07C not started. |
| 2026-12-18 | Phase 07 MVP response workflows | Connected Production & Anomalies to prediction-run history/results; added persisted run-linked investigations, incident lifecycle, in-app notifications, farm audit history, frontend response workspace, and focused regression tests. Reused the existing investigator and file storage. The live authenticated workflow could not complete because the runtime lacks JWT signing configuration and the configured store has no accepted CSV batch; temporary-storage API tests cover the successful processing path. No dependency, model, dataset, synthetic configuration, `.env`, or commit was changed. | Full backend: 272 passed, 3 Windows symlink tests skipped; WSL symlink checks: 3 passed; frontend build/lint and 13 tests passed; HTTP checks covered isolated backend/Vite health and proxy routing. Exact outputs and live limitations are in `test-results.md`. | Workflow implementation and automated verification complete; live end-to-end acceptance remains conditional on local JWT configuration and an accepted ingestion. Phase 08 not started. |

## Logging rules

- Record what changed, not what was intended to change.
- Identify files or deliverables and the exact checks/results.
- Explicitly state when no application behavior was implemented.
- Keep failed, blocked, and not-run checks visible; do not turn them into pass results.
- Update this log only in an authorized task.
