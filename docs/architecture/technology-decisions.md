# BrooderWatch Technology Decisions

**Status:** Records locked project decisions and architectural exclusions supplied for Phase 00. This is not a record of implementation or deployment.

## Decision register

| ID | Area | Decision | Status | Rationale / constraint |
|---|---|---|---|---|
| TD-001 | Application architecture | Use a modular monolith, not microservices. | Approved | Keep backend domain capabilities cohesive in one FastAPI application; do not introduce independent backend services. |
| TD-002 | Backend runtime and framework | Python 3.12.9 and FastAPI. | Approved | Locked project baseline. |
| TD-003 | Frontend | React, Vite, and TypeScript. | Approved | Locked project baseline. |
| TD-004 | Data processing | Pandas and NumPy. | Approved | Locked project baseline. |
| TD-005 | Anomaly detection | Scikit-learn Isolation Forest. | Approved | Use the specified model family; model lifecycle and evaluation remain future design work. |
| TD-006 | Risk assessment | Deterministic business rules. | Approved | Risk must remain reproducible and distinct from anomaly detection. Rules and thresholds are not yet specified. |
| TD-007 | AI investigation | Restricted Gemini integration grounded in available evidence. | Approved | Bound AI to evidence; it must not provide disease diagnosis, medication recommendations, or equipment control. |
| TD-008 | Authentication | JWT and Argon2. | Approved | Token policy, claims, key handling, and account lifecycle remain to be designed before implementation. |
| TD-009 | Initial persistence | Controlled file-based storage. | Approved | Initial storage choice. File format, layout, concurrency, recovery, and retention are unresolved implementation details. |
| TD-010 | Deployment | Docker Compose, Nginx, and AWS EC2. | Approved target | Target only; no deployment implementation is implied. |
| TD-011 | Cloud storage | EBS and private S3. | Approved target | The responsibilities, access policy, backup, and recovery flow require later design. |
| TD-012 | Monitoring | CloudWatch. | Approved target | Metrics, logs, alarms, and retention are not yet defined. |
| TD-013 | Workspace and Docker data | Project workspace is `E:\BrooderWatch`; existing Docker storage remains on `C:` for now. | Approved | Do not relocate Docker storage or change workspace settings as part of this documentation task. |
| TD-014 | Cost and complexity | No paid SaaS, paid vector database, or unnecessary AWS services. | Approved | Keep the solution within the specified scope and avoid unapproved service expansion. |

## Explicitly excluded technologies and capabilities

Do not introduce PostgreSQL, Redis, RDS, EKS, ECS, Kubernetes, NAT Gateway, microservices, or multi-agent runtime orchestration. Do not implement disease diagnosis, medication recommendations, or equipment control.

An excluded technology cannot be reintroduced by describing it as optional, a future default, or an implied prerequisite. Reconsideration requires explicit approval and a decision-log entry.

## Proposed design notes (not locked decisions)

The following are proposed engineering practices and still need to be made concrete in implementation plans:

- Keep ingestion, processing, anomaly detection, risk assessment, authentication, and evidence investigation as cohesive modules within the backend monolith.
- Separate deterministic risk rules from Isolation Forest outputs and retain the evidence needed to explain each result.
- Restrict the Gemini integration to a deliberately selected evidence payload and validate its output before presenting it.
- Use controlled access to application files and separate application storage from private S3 backup/object workflows.
- Define deployment hardening, secrets, TLS, backups, observability, and failure recovery before production deployment.

These notes do not prescribe API routes, schemas, file formats, thresholds, IAM policies, or operational targets.

## Unresolved decisions and dependencies

### TD-U01 — Layer-observation contract and mortality inputs

The previously discussed layer-observation data contract omitted `opening_birds`. That field is needed for mortality-rate calculations, but its definition, source of truth, denominator semantics, calculation formula, time-window behavior, and reconciliation policy are not specified. A non-binding proposal is documented in [data-contract.md](data-contract.md); proposal completion does not close this decision.

**Required handling:** obtain owner approval for the relevant Phase 00 Step 00.3 decisions before implementing the dependent contract or mortality-rate calculation. Do not invent a schema, denominator, formula, or reconciliation policy.

### Other details to settle in their authorized phases

- Canonical input contract, including fields, types, units, validation, and error reporting.
- File storage format/layout, atomic writes, concurrency behavior, access controls, backup, retention, and recovery.
- API contract and authentication/token policy.
- Feature definitions, model lifecycle/evaluation, and deterministic risk rules/thresholds.
- Evidence selection, privacy controls, provider failures, and output validation for Gemini.
- Deployment network/security design, IAM, secrets, TLS, monitoring signals, alarms, and operational targets.

These are not permission to guess. Resolve each before implementation depends on it and record material decisions in `decision-log.md`.
