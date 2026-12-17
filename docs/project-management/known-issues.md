# BrooderWatch Known Issues and Open Requirements

This file lists confirmed gaps and unresolved requirements. An item is not a defect in implemented software unless implementation exists and evidence demonstrates it.

## Open requirements

### KI-001 — Missing `opening_birds` requirement in layer-observation contract

- **Status:** Open; proposal prepared for owner review in Phase 00 Step 00.3.
- **Impact:** Mortality-rate calculation depends on a denominator and cannot be safely specified from the current contract.
- **Known facts:** The previously discussed layer-observation contract omits `opening_birds`; the field is needed for mortality-rate calculations.
- **Unknowns that must not be guessed:** Field definition and source, denominator semantics, calculation formula, time window, movement treatment, and reconciliation policy.
- **Proposal:** See [data-contract.md](../architecture/data-contract.md). Candidate names and rules in that document are unapproved.
- **Required action:** Obtain owner decisions before implementing dependent validation, population reconciliation, or mortality calculations. The proposal does not resolve this issue.

### KI-002 — Input data contract not approved

- **Status:** Proposal prepared; approval open.
- **Impact:** CSV ingestion and dependent analytics cannot be implemented authoritatively until exact field names, types, units, period semantics, and validation behavior are approved.
- **Required action:** Review the candidate design in [data-contract.md](../architecture/data-contract.md), record decisions, then finalize the contract before Phase 02.

### KI-003 — File storage operational behavior not specified

- **Status:** Open.
- **Impact:** File layout, concurrency, crash safety, access control, backup, retention, and recovery cannot be assumed.
- **Required action:** Define the required guarantees before relying on storage in production.

### KI-004 — Security and deployment details remain to be designed

- **Status:** Open.
- **Impact:** JWT policy, secrets, Gemini data minimization, deployment access controls, IAM, TLS, logging, and alerting need explicit implementation decisions.
- **Required action:** Resolve each before implementing or deploying the affected capability.

### KI-005 — Population scope, period, and identity semantics undecided

- **Status:** Open.
- **Impact:** Duplicate detection, overlap checks, bird movement accounting, and period-based calculations depend on a stable population identity and time convention.
- **Required action:** Approve population scope, identifiers, period grain/boundaries/timezone, duplicate/correction semantics, and overlap policy before ingestion persistence.

### KI-006 — Bird movement and reconciliation policy undecided

- **Status:** Open.
- **Impact:** Closing population and any denominator involving changing populations cannot be verified without defining incoming/outgoing movement categories, deaths, count sources, and discrepancy handling.
- **Required action:** Approve movement representation, death definition, closing-count source, reconciliation equation/tolerance, and failure disposition before dependent calculations.

### KI-007 — CSV import and data-quality disposition undecided

- **Status:** Open.
- **Impact:** Unknown columns, invalid rows, duplicates, and count discrepancies cannot be safely accepted or rejected under an unspecified policy.
- **Required action:** Approve strictness, error reporting, batch atomicity, quarantine/rejection policy, quality statuses, and correction workflow before ingestion.

### KI-008 — README wording may imply unimplemented functionality is complete

- **Status:** Open; README preserved pending report of the proposed correction.
- **Impact:** The README says the platform is “Built with” the planned stack and “delivers” operational insights, while the inspected repository contains no application implementation. Readers may interpret planned capabilities as already implemented.
- **Required action:** Review the proposed wording in the Phase 00.2 audit report. Do not change the README until that proposal has first been presented.

## Implementation defects

No implementation defect is recorded by this documentation-only task. This statement is limited to the inspected baseline and does not certify unimplemented features.

## Closure and updates

When an item is resolved, record the decision in `decision-log.md`, identify the evidence or approved contract, and update this file in an authorized task. Do not close an item based only on an assumed default or an undocumented implementation.
