# BrooderWatch Implementation Roadmap

## Status and estimates

This roadmap records the supplied plan and measurable phase gates. Estimates are planning estimates, not elapsed time or evidence of completed work.

- Planned implementation effort: **60 hours**
- Contingency: **8 hours**
- Total planned envelope: **68 hours**
- Current phase: **Phase 00 — Architecture, repository, contracts and environment**
- Current authorized work: **Phase 00 Step 00.2 audit and Step 00.3 data-contract proposal; owner decisions remain pending**

No phase after the currently authorized task may begin without explicit user approval.

## Phase plan and gates

| Phase | Scope | Estimate | Exit gate (all applicable criteria must be evidenced) |
|---|---|---:|---|
| 00 — Architecture, repository, contracts and environment | Establish architecture/governance docs, resolve required contracts, and verify the development environment. | 3 h | All required Phase 00 decisions and contracts are recorded; the layer-observation contract explicitly resolves `opening_birds`, its meaning, denominator, formula, and reconciliation policy before mortality calculation work; environment checks are recorded; no critical architecture question is silently assumed. |
| 01 — Backend foundation and file storage | Establish backend foundation and controlled file-based persistence. | 4 h | Backend starts under the approved runtime; storage read/write behavior, validation, access boundaries, and failure handling have executable tests; no excluded database or cache is introduced; all phase tests pass. |
| 02 — Dataset and CSV ingestion | Implement the approved data import contract. | 5 h | Contract-approved valid and invalid input fixtures are exercised; required-field/type/format validation and error reporting match the contract; accepted records are traceable; all phase tests pass. No column names are presumed before contract approval. |
| 03 — Feature engineering and analytics | Prepare approved features and analytics. | 4 h | Each approved feature has documented units, missing-data behavior, and a deterministic test case; outputs match expected values on the fixture set; unresolved contract dependencies block completion rather than being guessed. |
| 04 — ML anomaly detection and risk scoring | Apply Isolation Forest and deterministic business rules. | 6 h | Model and rule behavior are tested separately against approved fixtures; risk results are reproducible from versioned/documented rules; evaluation evidence and limitations are recorded; no disease or treatment conclusions are produced. |
| 05 — Restricted Gemini evidence investigator | Integrate constrained evidence-grounded investigations. | 7 h | Tests prove the request includes only approved available evidence, handles provider failure and malformed output explicitly, and does not present unsupported claims as facts; privacy and review safeguards are documented; no diagnosis, medication advice, or equipment control is present. |
| 06 — React frontend and API integration | Build the frontend and connect it to approved backend interfaces. | 8 h | Production build succeeds; key authorized user flows pass component/integration checks; loading, empty, validation, and API error states are represented; no contract is fabricated client-side. |
| 07 — Authentication, incidents and notifications | Implement approved identity and incident/notification behavior. | 5 h | JWT/Argon2 flows and authorization boundaries have positive and negative tests; incident/notification behavior matches an approved contract; secrets are not committed; all phase tests pass. |
| 08 — Observability, resilience and reliability | Add operational signals and failure handling. | 7 h | Agreed health, log, metric, and alert signals are exercised; storage, AI-provider, and application failure paths are tested; recovery/retention expectations are recorded; no unapproved monitoring service is added. |
| 09 — Docker and AWS deployment | Prepare the approved Compose/Nginx/EC2 target and EBS/private-S3/CloudWatch integrations. | 5 h | Deployment configuration is validated; access, secrets, TLS, storage, and monitoring settings are reviewed against approved design; an authorized deployment/recovery check is evidenced; no excluded AWS service is introduced. |
| 10 — Integration, failure testing and submission | Integrate, validate failure paths, and prepare evidence. | 6 h | Full agreed test suite passes; documented failure scenarios have results; known issues and limitations are current; submission evidence matches the implemented system and contains no unsupported completion claim. |

The gates are acceptance targets, not claims that a phase has been implemented. Any numeric performance, availability, or data-volume target must be explicitly agreed in the relevant phase; none is fabricated here.

## Phase 00 step control

| Step | Purpose | Status |
|---|---|---|
| 00.1 | Repository and environment foundation inspection | Inspection performed for this task; broader environment readiness is not asserted. |
| 00.2 | Establish project architecture and engineering governance documentation | Documentation deliverables created and validated only after this task's execution. |
| 00.3 | Design contracts and record outstanding architecture/environment decisions | Data-contract proposal prepared for owner review; `opening_birds` definition, denominator, formula, reconciliation policy, and other contract decisions remain open. No dependent implementation is authorized by this proposal. |

Phase 00 cannot pass its gate until its required decisions and environment evidence are actually recorded.

## Estimate summary

| Phases | Estimate |
|---|---:|
| 00–10 implementation plan | 60 h |
| Contingency | 8 h |
| Total | 68 h |

Estimates do not include an assertion that the listed work is complete. Update status and actual effort only from execution evidence.
