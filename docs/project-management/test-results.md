# BrooderWatch Test and Validation Results

This document records observed validation evidence. A planned test is not a result. Application test suites and runtime behavior are not represented as passing unless actually executed.

## Phase 00 Step 00.2 — Documentation baseline

**Execution date:** 2026-12-17
**Scope:** Documentation and permanent Cursor project rule only. No application code, dependency, or runtime behavior was changed.

| Check | Result | Evidence / notes |
|---|---|---|
| Confirm working directory | Passed | Observed `E:\BrooderWatch`. |
| Inspect branch and worktree | Passed | Branch `main`; initial `git status --short --branch` reported `## main...origin/main` with no changes. |
| Inspect repository files and README | Passed | Only tracked file was `README.md`; its existing product description was read and preserved. |
| Inspect existing Cursor rules | Passed | No existing `.cursor` rules were present. |
| Confirm deliverable set and scope | Passed | All 11 requested files exist; the only created files are the requested `.cursor/rules/` file and 10 requested files under `docs/`. |
| Validate Markdown links and fences | Passed | Relative Markdown links resolve; fenced code blocks are balanced across all 10 `.md` files. |
| Validate whitespace and final newlines | Passed | All 11 created files have no trailing whitespace and end with a newline. |
| Run Git whitespace check | Passed | `git diff --check` returned no errors. Note: the new files are untracked at this point, so the separate scoped-file whitespace check above covered their contents. |
| Preserve README | Passed | `README.md` has no tracked diff; it was not modified. |
| Application/unit/integration tests | Not run | No application code or runtime behavior was added; the inspected baseline contains no application/test suite. |

## Phase 00.2 audit and Phase 00.3 contract proposal

**Execution date:** 2026-12-17
**Scope:** Read-only audit followed by authorized documentation changes to the contract proposal and related project-management records, plus narrow corrections to inconsistent architecture/roadmap wording. No application functionality, dependency, or runtime behavior was added.

### Audit findings

- The inspected architecture, technology register, engineering guidance, roadmap, Cursor rules, and README consistently identify a modular monolith and the approved technology stack/exclusions.
- The system architecture already separated approved constraints, proposed design, and unresolved matters. The new data-contract proposal uses explicit proposal labels and records owner decisions rather than treating candidates as approved.
- The phase order and acceptance gates are coherent. The roadmap's Step 00.3 row said “Pending explicit authorization” even though this task authorized contract design; corrected it to show proposal preparation and owner approval still pending. The roadmap now identifies the authorized current work.
- The original test-results document had a duplicated application-tests “Not run” row; removed the duplicate.
- The system-architecture and technology-decision wording was clarified so a proposal does not imply the owner decision is resolved.
- The README says the platform is “Built with” the planned stack and “delivers” operational insights, but the inspected repository has no application implementation. This could imply unimplemented functionality is complete. README was preserved as instructed; a proposed correction is presented in the final report before any edit.
- No invented final CSV contract, accepted poultry-field set, mortality formula, denominator, or reconciliation policy was introduced.

### Validation

| Check | Result | Evidence / notes |
|---|---|---|
| Confirm repository location and inspect status | Passed | `E:\BrooderWatch`; branch `main`; pre-existing untracked `.cursor/` and `docs/` from the preceding documentation task were present and preserved. |
| Inspect all requested audit documents and README | Passed | Read each named file; system-architecture.md was read in bounded ranges because the initial full read was truncated. |
| Check Mermaid validator availability | Not available | `Get-Command` found no `mmdc` or `mermaid`; no package was installed. Mermaid syntax was reviewed manually, not run through a Mermaid parser. |
| Review Mermaid source | Manual review only | Both existing `flowchart` diagrams in `system-architecture.md` were inspected; deployment `subgraph` delimiters and fenced blocks are balanced. No parser-based syntax validation was available. |
| Check Markdown links, headings, tables, fences, and whitespace | Passed | PowerShell static check covered 12 `.md`/`.mdc` files: all Markdown files have headings, relative links resolve, table row widths are consistent, fences are balanced, and no trailing whitespace/missing final newlines were found. |
| Check scope, application-code absence, and final Git status | Passed | No application source or deployment implementation files were created. `git status --short` reports `?? .cursor/` and `?? docs/`; these are the documentation/rules paths from this work, with no other status entries. |
| Verify README preservation and Git whitespace | Passed | `git diff --exit-code HEAD -- README.md` succeeded; `git diff --check` reported no errors. |
| Dependency installation | Not performed | No packages or tools were installed. |
| Application/unit/integration tests | Not run | Documentation-only changes; no application code or test suite is present in the inspected repository. |

## Future result entry template

| Date | Phase / step | Command or check | Result | Evidence / limitations |
|---|---|---|---|---|
| YYYY-MM-DD | Phase NN, Step NN.N | Exact command/check | Passed / failed / blocked / not run | Observed output and scope |

## Phase 07B — Ingestion-to-prediction workflow

**Execution date:** 2026-12-18
**Scope:** Phase 07B implementation and regression validation. Phase 07B-2 changes were preserved. No dependency was installed, and no commit or push was performed.

| Check | Result | Evidence / notes |
|---|---|---|
| Full backend suite | Passed | `.venv\Scripts\python.exe -m pytest tests\backend` — **238 passed, 1 skipped in 192.54s**. |
| Focused new and existing observation/run tests | Passed | `pytest tests/backend/test_prediction_runs.py tests/backend/test_prediction_run_api.py tests/backend/test_observations.py` — **55 passed in 21.59s**. |
| Frontend production build | Passed | `npm run build` in `frontend`; Vite completed and emitted the production build. |
| Frontend lint | Passed | `npm run lint` in `frontend`; no warnings reported. |
| Frontend tests | Passed | `node --experimental-strip-types --test tests/*.test.ts` in `frontend` — **9 passed, 0 failed**. |
| Asia/Kolkata timezone resolution | Passed | Current Windows Python environment resolved `ZoneInfo("Asia/Kolkata")`; no timezone package was installed. |
| Git whitespace validation | Passed | `git diff --check` returned no errors. |
| Commit/push | Not performed | Explicitly excluded from this task. |

The single skipped backend test remains skipped by the existing suite. No other test failures were observed.

## Phase 07B acceptance corrections

**Execution date:** 2026-12-18
**Scope:** Broiler prediction guard, configuration-root/candidate symlink containment, persisted prediction artifact integrity, and directly related tests/docs. No dependency was installed and no commit or push was performed.

| Check | Result | Evidence / notes |
|---|---|---|
| Targeted ingestion/prediction tests | Passed | `.\.venv\Scripts\python.exe -m pytest tests\backend\test_observations.py tests\backend\test_prediction_runs.py tests\backend\test_prediction_run_api.py -v` — **79 passed, 2 skipped in 28.16s**. The two configuration symlink tests skipped because this Windows environment did not permit symlink creation. |
| Full backend suite | Passed | `.\.venv\Scripts\python.exe -m pytest tests\backend -v` — **262 passed, 3 skipped in 202.28s**. The skipped tests are the two new configuration symlink tests and existing storage symlink test; Windows did not permit directory/file symlink creation. |
| Frontend production build | Passed | `npm run build` in `frontend`; TypeScript build passed and Vite built 59 modules in 481ms. |
| Frontend lint | Passed | `npm run lint` in `frontend`; exit code 0, no warnings. |
| Frontend tests | Passed | `node --experimental-strip-types --test tests/*.test.ts` in `frontend` — **9 passed, 0 failed, 0 skipped**. These cover the API client and presentation-state helper. No React component test library/renderer exists in the installed project dependencies, so no component-level tests were added. |
| Git whitespace validation | Passed | `git diff --check` returned no errors after the corrections and documentation updates. |
| Symlink containment runtime verification | Not verified on this host | The new candidate-file and configuration-root symlink tests are active on platforms where symlinks can be created. Both were skipped on this Windows host; their behavior still requires execution in a symlink-capable environment before treating that specific runtime check as verified. |
| Symlink skip reason | Confirmed | `.\.venv\Scripts\python.exe -m pytest tests\backend\test_prediction_runs.py tests\backend\test_storage.py -k symlink -rs` — **3 skipped, 58 deselected in 6.32s**. The two new tests report `This platform does not permit creating the required symlink: OSError`; the existing storage test reports the Windows directory-symlink restriction. |
| Protected assets and dependencies | Passed | Git status showed no changes to `.env`, `.vscode/settings.json`, datasets, models, or existing synthetic configurations. No dependency installation or manifest change occurred. |

No backend or frontend test failures occurred. The symlink tests were not counted as passing.

## Phase 07 MVP response workflows and final integration verification

**Execution date:** 2026-12-18

**Scope:** Connected the production/anomaly and AI investigation/response pages to existing APIs and added persistent investigation, incident, notification, and audit workflows. Existing Phase 07B changes and current local admin data were preserved. No dependency was installed; no commit or push was performed.

| Check | Result | Evidence / notes |
|---|---|---|
| Synthetic observation date range | Passed | Read-only inspection: 215 records, earliest `2025-05-01T09:00:00+00:00`, latest `2025-12-01T09:00:00+00:00`; all source timestamps carry UTC `+00:00`. Existing backend tests cover inclusive date filtering, empty ranges, invalid ranges, and source/farm/flock selection. |
| Response-workflow backend tests | Passed | `\.venv\Scripts\python.exe -m pytest tests\backend\test_response_workflow.py tests\backend\test_response_workflow_api.py -v` â€” **10 passed in 9.48s**. Covers lifecycle, persistence, recovery, evidence, incident transitions, notifications, audit, role/farm scoping, missing/corrupt storage, and provider failure. |
| Full backend suite | Passed with platform skips | `\.venv\Scripts\python.exe -m pytest tests\backend -v` â€” **272 passed, 3 skipped in 201.74s**. All three skips are symlink creation cases on Windows. |
| Linux symlink security tests | Passed | `wsl.exe -d Ubuntu --cd /mnt/e/BrooderWatch -- /home/talari/.venvs/brooderwatch/bin/python -m pytest tests/backend/test_prediction_runs.py tests/backend/test_storage.py -k symlink -v -rs` â€” **3 passed, 62 deselected in 9.30s**. The storage test calls `storage.ensure_directories()` before creating its symlink. |
| Frontend production build | Passed | `npm.cmd run build` in `frontend`; TypeScript succeeded and Vite built 64 modules in 459ms. `npm.cmd` was used because PowerShell script execution blocks the `npm.ps1` shim. |
| Frontend lint | Passed | `npm.cmd run lint` in `frontend`; exit code 0, no lint output beyond the script banner. |
| Frontend tests | Passed | `node --experimental-strip-types --test tests/*.test.ts` in `frontend` â€” **13 passed, 0 failed, 0 skipped** in 328.84ms. Covers auth/prediction API clients and investigation, incident, and notification state helpers. No component-test dependency was added. |
| Isolated live backend HTTP | Partial | Backend started with a temporary storage root populated from copies of the existing synthetic input/config files; the existing model artifact loaded. `/api/v1/health`: **200**; `/openapi.json`: **200**; unauthenticated `/api/v1/farms`: **401**; valid-shaped login probe: **503**. No project observation, auth, or prediction records were changed. |
| Frontend and proxy HTTP | Passed for unauthenticated paths | Vite page on automatically selected `localhost:5174`: **200**; Vite `/api/v1/health` proxy: **200**; proxied protected farm list: **401**. An existing Vite-related Node process occupied the default port; it was not stopped. Only the Vite process started for this check was stopped. This was HTTP-level verification, not browser automation. |
| Live authentication blocker | Confirmed | Runtime startup logged that JWT signing configuration was unavailable. `.env` was checked for variable names/presence only: expected `BROODERWATCH_JWT_SECRET_KEY` and bare `JWT_SECRET_KEY` were absent; no values were printed. Login returned **503**, so the provisioned admin could not be used for a live sign-in in this verification. No configuration was changed. |
| Live prediction/Gemini/incident workflow | Not run against project data | No accepted CSV ingestion exists in configured local storage. The authenticated end-to-end workflow was exercised by temporary-storage API tests with a test model bundle and mocked investigation success/failure. A live Gemini request was not made. |
| Git whitespace and protected paths | Passed | Final `git diff --check` returned exit code 0. `git status` showed no changes to `.env`, `.vscode/settings.json`, model artifacts, dataset/configuration paths, or the Windows `.venv`. The pre-existing untracked `data/auth/users.json` provisioning file was left untouched. |

Implementation and automated verification are complete, but live acceptance remains conditional on valid local JWT signing configuration and an accepted CSV ingestion with verified farm/flock configuration. Phase 08 was not started.
