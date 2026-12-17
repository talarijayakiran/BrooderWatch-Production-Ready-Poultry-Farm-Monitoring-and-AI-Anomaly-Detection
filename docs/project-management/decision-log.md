# BrooderWatch Decision Log

This log records approved decisions and unresolved questions. Do not convert a proposal into an approved decision without explicit approval. Detailed technology rationale is in [technology-decisions.md](../architecture/technology-decisions.md).

## Approved decisions

| ID | Decision | Date / source | Status |
|---|---|---|---|
| DL-001 | BrooderWatch is a modular monolith, not microservices. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-002 | Backend uses Python 3.12.9 and FastAPI; frontend uses React, Vite, and TypeScript. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-003 | Processing uses Pandas and NumPy; anomaly detection uses Scikit-learn Isolation Forest. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-004 | Risk assessment uses deterministic business rules. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-005 | Gemini is a restricted, evidence-grounded investigation integration. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-006 | Authentication uses JWT and Argon2. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-007 | Initial persistence is controlled file-based storage. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-008 | Deployment target is Docker Compose, Nginx, and AWS EC2; cloud storage uses EBS and private S3; monitoring uses CloudWatch. | User-provided Phase 00 baseline, 2026-12-17 | Approved target |
| DL-009 | Workspace is `E:\BrooderWatch`; existing Docker storage remains on `C:` for now. | User-provided Phase 00 baseline, 2026-12-17 | Approved |
| DL-010 | Exclude PostgreSQL, Redis, RDS, EKS, ECS, Kubernetes, NAT Gateway, microservices, multi-agent runtime orchestration, disease diagnosis, medication recommendations, equipment control, paid SaaS, and paid vector databases. | User-provided Phase 00 baseline, 2026-12-17 | Approved |

## Unresolved decisions

| ID | Question / missing information | Required by | Status |
|---|---|---|---|
| DL-U01 | The layer-observation contract omits `opening_birds`. A proposal exists in [data-contract.md](../architecture/data-contract.md), but owner approval is required for its meaning/source, denominator, formula, time-window semantics, and reconciliation policy. No schema or calculation may be inferred. | Before dependent contract or mortality implementation | Open |
| DL-U02 | Approve the canonical input/CSV contract, including exact field names, types, units, null behavior, validation, and error handling. Candidate fields in [data-contract.md](../architecture/data-contract.md) are not approved columns. | Before CSV ingestion implementation | Open |
| DL-U03 | Define file storage format/layout and operational guarantees (access, atomicity, concurrency, backup, retention, recovery). | Before relying on file storage operationally | Open |
| DL-U04 | Define JWT claims/expiry/key management and authorization policy. | Before authentication implementation | Open |
| DL-U05 | Define feature semantics, anomaly model evaluation, and deterministic risk rules/thresholds. | Before analytics and scoring implementation | Open |
| DL-U06 | Define evidence minimization, output validation/review, and provider failure behavior for Gemini. | Before enabling the investigator | Open |
| DL-U07 | Define deployment security, IAM, secrets, TLS, observability signals, and operational targets. | Before deployment | Open |
| DL-U08 | Choose the population entity, identifier source, and observation grain/period boundaries and timezone semantics. | Before accepting observation CSVs | Open |
| DL-U09 | Define `opening_birds` and `closing_birds` source, point-in-time meaning, and first-period/carry-forward behavior. | Before population reconciliation or mortality calculation | Open |
| DL-U10 | Select required incoming/outgoing movement categories and whether aggregate totals or event-level movement records are required; define transfer treatment. | Before population reconciliation | Open |
| DL-U11 | Define which events count as `deaths`, including treatment of culls, missing birds, and unaccounted losses. | Before mortality calculation | Open |
| DL-U12 | Approve the population reconciliation equation, discrepancy tolerance, and reject/quarantine/warn/correction policy. | Before using closing counts or deriving metrics | Open |
| DL-U13 | Approve mortality numerator, denominator, time basis, scale, rounding, aggregation, and behavior for zero/missing/inconsistent inputs. | Before mortality calculation or reporting | Open |
| DL-U14 | Choose observation identity, duplicate/re-import/correction semantics, and overlapping-period policy. | Before ingestion persistence | Open |
| DL-U15 | Choose unknown-column behavior, whole-file versus partial-row acceptance, quality-status vocabulary, and required provenance. | Before CSV ingestion implementation | Open |

## Proposed architecture items

The modular backend boundaries and data/deployment flows in [system-architecture.md](../architecture/system-architecture.md), and the observation field/validation options in [data-contract.md](../architecture/data-contract.md), are proposals for implementation planning. They do not add decisions to the approved register and must not be used to fill the unresolved items above.

## Change procedure

For each material decision, record a unique ID, the decision/question, rationale, approval source/date, status, and affected work. Preserve prior decisions when superseded and link the replacement. Do not rewrite an unresolved item as resolved without the actual decision.
