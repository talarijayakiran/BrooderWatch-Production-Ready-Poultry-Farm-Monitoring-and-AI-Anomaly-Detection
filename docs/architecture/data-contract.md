# BrooderWatch Poultry Observation Data-Contract Proposal

**Status: PROPOSAL — NOT APPROVED.** This document frames contract choices for owner review. It does not define a final schema, CSV header, poultry business rule, mortality formula, or implemented behavior. Every field name below is a candidate label, not an approved source column.

## 1. Purpose and scope

This proposal identifies the data needed to represent a poultry observation period and to reason safely about bird-population accounting and mortality calculations. Its immediate purpose is to support Phase 00 contract review before CSV ingestion or dependent analytics are implemented.

The scope is limited to observation identity, time, and population accounting relevant to the unresolved `opening_birds` requirement. It does not define environmental observation fields, a canonical CSV schema, API payloads, storage format, or application behavior. The locked stack and modular-monolith architecture remain unchanged.

### Status labels

- **Required candidate:** proposed as necessary for a reliable MVP, but not approved.
- **Optional candidate:** potentially useful, but not proposed as a prerequisite for the MVP.
- **Unresolved:** cannot be made required or optional until an owner selects a definition or policy.

All rows are proposals pending owner approval, including the rows labeled “Required candidate.”

## 2. Known requirements

1. BrooderWatch requires CSV ingestion and poultry-farm monitoring.
2. The previously discussed layer-observation contract omitted `opening_birds`.
3. Bird mortality-rate calculations need a valid population denominator.
4. The observation period, denominator semantics, movement accounting, and reconciliation policy have not been approved.
5. Do not invent a final schema, field definitions, CSV column names, formula, or business policy.
6. This design task does not authorize implementation. See [the decision log](../project-management/decision-log.md) and [phase acceptance](../project-management/phase-acceptance.md).

## 3. Proposed observation entity

**Unapproved concept:** one observation represents a specific flock or other owner-defined bird population over one explicitly bounded period. It carries enough identity and time information to distinguish records, and candidate count fields may describe population at the period boundary and during the period.

The owner must decide whether the business entity is a flock, house, batch, farm-wide population, or another scope. If movements between scopes are recorded, the chosen scope determines whether a transfer appears as an outgoing movement, an incoming movement, both, or neither in the same record.

### Proposed candidate field dictionary

Names in the “Candidate label” column are conceptual names only. Final names, CSV headers, requiredness, types, units, and nullability require approval.

| Candidate label | Approval status | Proposed meaning | Candidate data type / safe example | Notes and unresolved points |
|---|---|---|---|---|
| `observation_id` | Unresolved | Identifier for one accepted observation record. | String; example `obs-example-001` | Decide whether supplied by source or assigned on ingestion, uniqueness scope, stability across re-imports, and correction/version behavior. |
| `farm_id` | Required candidate | Identifies the farm to which the population belongs. | String; example `farm-example` | Candidate because ownership/scope isolation may require it. Source, format, and whether a single-farm deployment can omit it require approval. |
| `flock_id` | Required candidate | Identifies the bird population being observed. | String; example `flock-example` | Candidate only; decide whether this means flock, house, batch, or another stable population boundary and how identifiers are assigned. |
| `period_start` | Required candidate | Start boundary of the observation period. | Date or offset-aware timestamp; examples `2026-01-15` or `2026-01-15T00:00:00+05:30` | Choose date-only versus timestamp semantics and timezone policy. Do not accept naive timestamps without an approved interpretation. |
| `period_end` | Required candidate | End boundary of the observation period. | Same type family as `period_start`; example `2026-01-16` | Must use the same time basis as the start. Inclusive/exclusive semantics and allowed period length require approval. |
| `opening_birds` | **Unresolved** | Candidate count of live birds at the approved start boundary. | Non-negative integer if approved; example `1000` | Critical unresolved field: definition, source of truth, point-in-time semantics, whether it is directly observed or carried forward, and relationship to movements are not decided. |
| `incoming_birds` | Required candidate | Aggregate number of live birds entering the defined population during the period. | Non-negative integer if approved; example `12` | Need define which additions/movement types count and whether a transfer within the farm is counted. Aggregate alone does not preserve movement provenance. |
| `deaths` | Required candidate | Count of birds that died within the defined population and period. | Non-negative integer if approved; example `3` | Need define included events (for example, whether culls or unaccounted losses qualify), source, and attribution to period. |
| `outgoing_birds` | Required candidate | Aggregate number of live birds leaving the defined population during the period. | Non-negative integer if approved; example `5` | Need define which movement types count, including transfers, sales, and other removals; do not treat deaths as outgoing as well unless explicitly defined. |
| `closing_birds` | Required candidate | Candidate count of live birds at the approved end boundary. | Non-negative integer if approved; example `1004` | Decide whether this is directly counted, calculated, or both; count timing and reconciliation tolerance remain open. |
| `movement_type` | Optional candidate | Category for an individual bird movement. | Controlled string; no values proposed | Requires an approved movement taxonomy. No category list is prescribed here. |
| `movement_id` | Optional candidate | Identifier for one movement event. | String; no format proposed | Useful for deduplicating/auditing a detailed movement ledger; event-level movement capture is not yet an MVP requirement. |
| `movement_timestamp` | Optional candidate | Time of an individual movement. | Offset-aware timestamp; no value proposed | Needed for time-weighted population exposure; not required if the approved MVP uses only aggregate period totals and a non-time-weighted metric. |
| `source_record_id` | Optional candidate | Identifier assigned by the source system or file. | String; no format proposed | Distinct from a system-assigned observation identifier; uniqueness and source availability require approval. |
| `recorded_at` | Optional candidate | Time the observation was recorded or imported. | Offset-aware timestamp; no value proposed | Distinguishes event time from recording time; clock and timezone policy require approval. |
| `quality_status` | Unresolved | Status or disposition for records with validation/reconciliation concerns. | Controlled value set not proposed | Choose reject, quarantine, warning, or accepted-with-issue behavior before implementation. |

Count examples are illustrative only. They are not sample poultry records, accepted limits, or approved contract values.

## 4. Observation-period semantics

The following are design choices, not approved semantics:

1. **Entity grain:** choose the population boundary (for example, flock or house) and whether one record covers one interval for that population.
2. **Period convention:** choose either a half-open interval `[start, end)` (start included, end excluded) or another explicitly defined convention. Half-open intervals simplify adjacent-period comparisons but are only a proposal.
3. **Period duration:** choose a fixed daily interval, another fixed interval, or explicitly variable intervals. No duration is assumed here.
4. **Date/time representation:** choose date-only observations with an approved farm-local timezone, or offset-aware timestamps. If dates are accepted, define the timezone used to interpret day boundaries. If timestamps are accepted, define whether mixed offsets are normalized and how daylight-saving transitions are handled.
5. **Boundary counts:** define precisely when `opening_birds` and `closing_birds` are measured relative to the interval and movement events at a boundary.
6. **Event assignment:** define which period receives a death or movement exactly at a boundary.
7. **Gaps:** decide whether missing periods are allowed, must be backfilled, or make downstream calculations unavailable.

Do not silently treat local dates as UTC instants, infer a timezone, or assume a daily reporting cadence.

## 5. Bird-population accounting options

### Opening population

`opening_birds` could be:

- a physical count at the interval start;
- a closing count carried forward from the preceding interval;
- a count supplied by another approved source; or
- a reconciled value derived from a prior count and intervening movements.

These are alternatives, not interchangeable definitions. The owner must select the source of truth, handling for the first observation, and what happens when the carried-forward value differs from a physical count.

### Incoming and outgoing movements

Two broad recording approaches are available:

1. **Aggregate totals (simpler candidate):** period-level incoming and outgoing counts. This can support arithmetic reconciliation if movement scope and completeness are defined, but gives limited provenance and cannot independently deduplicate individual events.
2. **Event ledger (more auditable candidate):** individual movement records with a stable event identifier, type, count, event time, and source/destination population as applicable. This supports transfer pairing and time-weighted exposure but increases capture and validation requirements.

The owner must decide which movement types matter to the MVP. Potential categories such as purchases/additions, transfers, and other arrivals/departures are examples of questions, not an approved taxonomy. A cross-flock transfer may need consistent paired accounting; do not assume the pairing policy.

**MVP recommendation (unapproved):** begin with approved aggregate incoming/outgoing totals only if the owner accepts the resulting audit limitations. Add event-level detail only if required for reconciliation or mortality exposure. Do not omit movement totals if the approved population equation depends on them.

### Deaths and closing count

For reconciliation, deaths must have an explicit event definition and be counted exactly once. Decide whether culls, missing birds, or other removals are deaths, separate outgoing movements, or excluded from the metric.

One possible arithmetic identity is:

`expected_closing = opening + incoming - deaths - outgoing`

This identity is **not an approved business rule**. It assumes complete and consistently scoped counts for the same population and interval, no unmodeled additions/removals/adjustments, and that deaths are not also included in `outgoing`. Whether to calculate, compare, or use this identity requires owner approval.

Possible closing-count approaches:

- require a directly observed closing count and compare it with an expected value;
- calculate closing count from a complete approved event ledger; or
- permit either source and record which method produced the value.

Select one and define discrepancy handling. Never silently overwrite a recorded count with a calculated count.

## 6. Mortality calculation options and assumptions

### Numerator candidates

The numerator would ordinarily be a count of death events within the selected population and period. The owner must define which events count (including any culls, missing birds, or unobserved losses), event-time assignment, duplicate event handling, and how the count is obtained. The candidate field `deaths` is not yet a finalized definition.

### Denominator options

These are mathematical options with different assumptions, not approved business definitions:

| Option | Mathematical form | Assumptions / limitations |
|---|---|---|
| Opening population | `deaths / opening_birds` (optionally multiplied by 100 for a percentage) | Treats opening population as the at-risk base. Does not account for time spent at risk by incoming birds and can be misleading when population changes during the interval. The rate may exceed 100% if deaths include birds that arrived during the period while the opening count alone is used. |
| Average population | `deaths / average_population` (optionally × 100) | Requires an approved definition of average. A simple mean of opening and closing counts assumes that endpoints adequately represent the interval; it does not reflect when movements/deaths occurred. |
| Time-weighted exposure | `deaths / bird_time_exposure` (with an approved scale/unit) | Requires event timing or sufficiently granular population counts, a defined exposure unit, and explicit handling of intervals and boundary events. More precise but more demanding to collect and validate. |

`opening_birds` is a possible population input, not automatically the approved denominator. The denominator, period, numerator, scale, rounding, aggregation across periods, and presentation as a rate or percentage all require owner approval. No formula is finalized by this proposal.

### Invalid or unavailable values

- **Zero denominator:** mathematical division is undefined. Do not emit zero, infinity, or a success-shaped value. The owner must decide whether to mark the metric unavailable and how to represent the reason.
- **Missing denominator or counts:** do not substitute zero or a prior value unless an approved rule explicitly permits it.
- **Negative counts:** candidate count fields should reject negative values; this is a proposed validation rule requiring confirmation if legitimate correction/adjustment records are modeled separately.
- **Inconsistent counts:** a rate based on unreconciled counts may be misleading. The owner must decide whether calculation is blocked, flagged, or allowed with an explicit quality status.
- **Changing populations:** additions, departures, and transfers alter the population at risk; the selected denominator must state how they affect the calculation.

## 7. CSV validation proposal

The categories below are proposed validation concerns. They do not constitute a final CSV contract.

| Category | Proposed validation | Approval needed |
|---|---|---|
| Required versus optional | Validate only fields made required by the approved contract; distinguish absent columns from empty cells. | Final field list and requiredness. |
| Data types and formats | Parse identifiers as text; parse approved count fields as whole-number counts; parse dates/timestamps only under one approved timezone/format policy. Avoid locale-dependent implicit conversions. | Exact types, accepted date/time formats, timezone, units, and parsing strictness. |
| Missing and null values | Distinguish blank cells, explicit null tokens, and absent columns. Do not coerce missing counts to zero. | Null representation, field-level nullability, and rejected-row policy. |
| Negative/impossible values | Reject negative candidate bird counts. Validate period ordering and other bounds only after domain rules are approved. | Approved count limits and what qualifies as an adjustment or correction. |
| Duplicate records | Detect repeated approved identity keys within one file and against already accepted records. | Identity key, exact duplicate versus conflicting duplicate behavior, and re-import semantics. |
| Dates and periods | Reject unparseable dates, mixed unsupported formats, end-before-start, unsupported period lengths, and invalid timezone values. | Period convention, duration, boundary semantics, and timezone policy. |
| Population reconciliation | If the owner approves an equation, compare its expected closing value with the observed closing value; report discrepancy without silently changing source values. | Equation, tolerance, completeness assumptions, and reject/warn/quarantine outcome. |
| Unknown/unsupported columns | Option A: reject unknown headers for strict contract enforcement. Option B: accept but report/ignore explicitly approved extensions. Never silently treat unknown columns as authoritative data. | Strictness and forward-compatibility policy. |
| Error reporting | Report file/row/column location, error category, and actionable reason without echoing sensitive payloads unnecessarily. | Error format, localization, and exposure policy. |
| Rejected-row handling | Option A: atomic file rejection if any row fails. Option B: accept valid rows and quarantine rejected rows. Avoid partially committing rows without an explicit policy. | Batch atomicity, retry, correction, and quarantine policy. |

**Proposed MVP validation posture (unapproved):** stage and validate the complete file before persistence; return row/column-specific errors; do not partially accept a file unless the owner explicitly chooses partial acceptance. This favors predictable imports and avoids a mixed, silently incomplete population history.

## 8. Duplicate and overlapping-period options

### Identity and duplicate detection

Candidate identity strategies:

- a source-supplied stable observation ID;
- a composite natural key using the approved population scope and period boundaries; or
- a system-assigned ID plus a separate approved natural key for import idempotency.

An ingestion-generated identifier alone does not detect a duplicate re-import if it changes on each import. A content hash alone may also conflate distinct observations with identical values. Choose identity and correction semantics explicitly.

**Proposed MVP behavior (unapproved):** an identical record under the approved identity key is reported as a duplicate/idempotent re-import; a different record under the same key is a conflict, not an automatic overwrite. Owner must decide whether correction requires a new version, explicit replacement, or another process.

### Overlapping periods

Options include:

- prohibit overlapping periods for a given population;
- allow overlap only for different observation types or purposes; or
- permit overlap but mark it and exclude affected data from calculations.

**Proposed MVP approach (unapproved):** prohibit overlapping accepted periods for the same defined population, allow gaps, and require explicit correction/supersession for replacements. This simplifies period-based calculation but depends on a stable population identity, boundary convention, and approved exception policy.

## 9. Data-quality and reconciliation policy options

For every validation or reconciliation failure, choose among:

- reject the whole upload;
- quarantine the record or file for review;
- accept with a visible quality flag while excluding it from dependent calculations; or
- accept and calculate only where a documented rule says the data remain usable.

Possible reconciliation policies include exact equality, an explicitly approved tolerance, warning-only discrepancy, or blocking discrepancy. No tolerance, correction authority, or automatic adjustment is proposed as an approved rule.

**Proposed MVP approach (unapproved):** never silently repair counts; retain the supplied values and validation evidence; block dependent mortality calculation when required inputs are missing, invalid, or unresolved; require a human-approved correction or disposition. The owner must approve the actual status vocabulary and workflow.

## 10. Explicit owner decisions required before implementation

1. **Population scope:** Is an observation for a flock, house, batch, farm, or another unit? How are identifiers established and reused?
2. **Observation grain and period:** Are observations daily or variable-period? What boundaries, duration, inclusivity convention, and treatment of gaps apply?
3. **Time representation:** Date-only or timestamp? Which timezone is authoritative? How are boundary events and daylight-saving transitions handled?
4. **Observation identity:** Which source or composite key is authoritative? How are exact duplicates, conflicting duplicates, re-imports, and corrections handled?
5. **`opening_birds`:** What exactly does it count, at which instant, and from which source? Is it directly counted, carried forward, or derived? What is the first-period rule?
6. **Movement scope:** Which incoming/outgoing movement categories are required in the MVP? Are aggregate totals sufficient, or is an event ledger needed? How are transfers paired across populations?
7. **Death definition:** Which events count as deaths, and how are culls, missing birds, and unexplained losses treated?
8. **`closing_birds`:** Is it required and physically observed, calculated, or either? When is it measured relative to period end and movements?
9. **Reconciliation:** Is an arithmetic identity approved? What tolerance and discrepancy handling apply? Can any value be corrected automatically? (Recommendation: no silent correction.)
10. **Mortality definition:** Which numerator and denominator option is authoritative? What period, scale, rounding, aggregation, and display semantics apply? How are zero or incomplete populations represented?
11. **CSV schema and parsing:** Approve exact header names, types, nulls, formats, units, encoding/delimiter expectations, and unknown-column policy.
12. **Import failure policy:** Reject the entire file or allow valid rows while quarantining rejects? What identity/correction behavior is allowed?
13. **Quality status and auditability:** Which validation statuses are persisted, who can resolve them, and what provenance is required?

Until these decisions are approved and recorded in the decision log, all candidate fields and behaviors in this document remain proposals. Work depending on them is blocked.

## 11. Recommended MVP approach

**Recommendation for owner consideration; not approved:**

1. Define one stable population scope and a single observation grain/period convention before accepting data.
2. Require explicit period boundaries and an approved timezone interpretation; prohibit unsupported or naive time values.
3. Resolve `opening_birds` as an explicit point-in-time count and document its source before selecting any denominator.
4. Capture period deaths and aggregate incoming/outgoing counts only if the owner confirms the categories and accepts reduced event-level provenance.
5. Require or explicitly disposition `closing_birds`; compare it with an approved population equation without mutating submitted values.
6. Start with no overlapping accepted periods for the same population; allow gaps only if downstream behavior for gaps is defined.
7. Stage whole-file validation, produce row/column-specific errors, and avoid partial acceptance unless explicitly approved.
8. Treat conflicting duplicate identity as an error requiring explicit correction; do not overwrite automatically.
9. Keep mortality unavailable until its numerator, denominator, population changes, and invalid-data behavior are approved.

This approach minimizes silent ambiguity and limits MVP event complexity while retaining enough candidate information to detect population inconsistencies. It still requires owner decisions; this section is not authorization to implement the listed rules.

## 12. Deliberately excluded from this proposal's MVP

- A finalized CSV header or complete poultry/environment observation schema.
- Unapproved environmental fields, units, thresholds, or derived features.
- An approved mortality formula, denominator, percentage scale, rounding rule, or threshold.
- Automatic count repair, inferred bird additions, or inferred losses.
- A mandatory detailed movement taxonomy or movement ledger before owner selection.
- Multi-farm/farm-wide aggregation semantics not explicitly approved.
- Disease diagnosis, medication recommendations, or equipment control.
- Application implementation, endpoints, persistence models, UI, ML, Gemini integration, or deployment behavior.

## 13. Approval and change control

The owner should answer the numbered questions in Section 10. Record each approved decision in [the decision log](../project-management/decision-log.md), update unresolved items and phase acceptance, and revise this proposal to show which choices were approved. Do not mark Phase 00.3 or Phase 00 accepted merely because this proposal exists.
