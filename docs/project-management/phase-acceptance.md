# BrooderWatch Phase Acceptance

## Acceptance policy

- A phase is accepted only when its required deliverables and measurable gate evidence are recorded.
- A roadmap estimate, document, successful build, or isolated test does not by itself establish phase completion.
- An unresolved requirement blocks dependent work; do not meet a gate by guessing.
- All acceptance evidence must reflect the actual implementation and test results.
- Phase 00 Step 00.2 documentation completion is not acceptance of Phase 00.
- No next phase starts without explicit user approval.

## Gate register

| Phase | Required evidence | Acceptance condition |
|---|---|---|
| 00 — Architecture, repository, contracts and environment | Approved architecture/decision records; required data contracts; environment check record; unresolved-decision status. | Required Phase 00 items are recorded; `opening_birds` definition, denominator, formula, and reconciliation policy are explicitly resolved before mortality work; environment evidence is available; no critical blocker is hidden. |
| 01 — Backend foundation and file storage | Backend startup evidence; storage tests including failure behavior; access and recovery decisions. | Startup succeeds in the approved environment; all required storage tests pass; no excluded storage technology is introduced. |
| 02 — Dataset and CSV ingestion | Approved CSV contract; valid/invalid fixtures; ingestion test results. | Every contract-defined required field and validation condition is covered by tests; results and errors match the contract; all relevant tests pass. |
| 03 — Feature engineering and analytics | Approved feature definitions and expected-value fixtures. | Each approved feature has an explicit definition, units, and missing-data behavior; fixture outputs match expected values; relevant tests pass. |
| 04 — ML anomaly detection and risk scoring | Model configuration/evaluation evidence; deterministic rule definitions; separate test results. | Anomaly and risk behavior are independently testable; deterministic results are reproducible; evaluation limitations are recorded; relevant tests pass. |
| 05 — Restricted Gemini evidence investigator | Evidence-boundary tests; provider failure and invalid-output tests; privacy/review design. | Tests verify bounded inputs and safe handling of failure and malformed responses; unsupported claims and excluded capabilities are absent; relevant tests pass. |
| 06 — React frontend and API integration | Production build; authorized user-flow tests; error/empty/loading-state evidence. | Build succeeds; agreed flows and required states pass checks; client behavior matches the approved API contract. |
| 07 — Authentication, incidents and notifications | Positive and negative authentication/authorization tests; incident/notification contract evidence. | Approved token and password-handling behavior is covered; unauthorized access is rejected; no secret is committed; relevant tests pass. |
| 08 — Observability, resilience and reliability | Signal/alert checks; dependency failure scenarios; recovery evidence. | Agreed operational signals are observable; critical failure paths have recorded results; recovery expectations are met by evidence. |
| 09 — Docker and AWS deployment | Configuration validation; security review evidence; deployment and recovery check. | Approved Compose/Nginx/EC2 target is configured and validated; storage, secrets, access, and monitoring match approved design; no excluded service is introduced. |
| 10 — Integration, failure testing and submission | Full agreed suite output; failure-test results; current known issues and submission evidence. | Full agreed tests pass or remaining failures are explicitly accepted by the user; failure results and limitations are documented; claims match implemented behavior. |

## Current acceptance status

- **Phase 00:** Not accepted. Step 00.2 has established the requested documentation baseline, but Step 00.3 and environment/contract gates remain outstanding.
- **Phase 01–10:** Not started or accepted by this task.
- **Phase 00.2 audit:** Performed for the named documents. Findings and narrow corrections are recorded in `test-results.md`; this audit does not itself constitute phase acceptance.
- **Phase 00.3 data-contract design:** Proposal prepared in [data-contract.md](../architecture/data-contract.md). It is not owner-approved and does not constitute contract acceptance.
- **Next gate blockers:** Owner approval of the `opening_birds` definition, population and period semantics, movement/death accounting, mortality definition, reconciliation policy, CSV contract and ingestion error behavior; plus the remaining Phase 00 environment evidence and decisions. See [decision-log.md](decision-log.md).
