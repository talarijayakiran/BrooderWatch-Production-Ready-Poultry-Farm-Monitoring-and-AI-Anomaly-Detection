# Phase 07B — Ingestion-to-prediction workflow

## Scope and boundary

An authorized farm administrator or operator can start an Isolation Forest run for one previously accepted CSV ingestion. The workflow requires verified farm and flock JSON configuration, uses accepted ingestion records for temporal context, and persists predictions only for the target ingestion. It reuses the existing observation validator, feature contract, loaded model bundle, and prediction function. It does not write to global `processed_features.csv` or change the existing `/api/v1/model/predictions` endpoint.

The current Isolation Forest is validated only for the existing synthetic layer-flock feature contract. Layer prediction runs are supported. Broiler configuration remains valid for farm registration and monitoring, but prediction runs for broiler flocks fail with `unsupported_flock_type` before history retrieval, feature engineering, or inference. Broiler prediction support requires a compatible validated model and feature contract; it is not provided by this phase.

An anomaly score is a model output for ranking unusual observations. It is not a disease probability, diagnosis, or farm-risk percentage.

## Operator-provisioned configuration

Configuration files are read beneath the configured data/storage root. They are never inferred or created from uploaded CSV values.

```text
configs/
  farm_config.json                 # existing synthetic configuration; unchanged
  flock_config.json                # existing synthetic configuration; unchanged
  farms/
    FARM-001.json
  flocks/
    FARM-001/
      FLOCK-001.json
```

Provision each farm file as JSON with these required fields:

```json
{
  "farm_id": "FARM-001",
  "timezone": "Asia/Kolkata",
  "provenance": {
    "kind": "operator_verified",
    "verified_by_user_id": "operator-user-id",
    "verified_at": "2026-12-17T12:00:00Z"
  }
}
```

Provision each flock file as JSON:

```json
{
  "farm_id": "FARM-001",
  "flock_id": "FLOCK-001",
  "flock_type": "layer",
  "placement_date": "2025-01-01",
  "provenance": {
    "kind": "operator_verified",
    "verified_by_user_id": "operator-user-id",
    "verified_at": "2026-12-17T12:00:00Z"
  }
}
```

The operator must verify the IDs, IANA timezone, flock type, and placement date before writing these files. IDs are validated before path construction. The resolved `configs` directory must remain within the resolved configured storage root, and each resolved farm/flock file must remain within both that storage root and the `configs` directory. Traversal and symlink escapes fail configuration loading. Extra fields, malformed JSON, invalid timezone, invalid provenance, noncanonical dates, and identity mismatches also fail configuration loading. Placement date is treated as immutable once observations exist. There is no configuration API or correction workflow.

The existing synthetic configuration files and their synthetic-source behavior remain unchanged. Uploaded-batch processing only looks at accepted ingestion sources and does not use the synthetic base as historical context. `Asia/Kolkata` resolution was verified in the project’s current Windows Python environment without installing a dependency.

## Historical context and temporal correctness

The requested target is read in full through `ObservationReader.read_ingestion_batch()`. The history reader uses the same targeted source discovery and strict `_records()`/`_parse_record()` path, excludes the synthetic base, and ignores rejected ingestion metadata. It does not use the paginated observation API.

History is selected from accepted ingestion files by validated observation identity and event time. Only records matching the target farm and flock and at or before the latest target UTC instant are retained. A same-instant candidate is included so the feature validator can reject it as a duplicate. Records after the latest target instant do not contribute. Source IDs are retained as run provenance in `history_source_ids`.

Target and history rows are combined and ordered by UTC instant before feature engineering. The existing feature validator remains an additional boundary: farm/flock and placement date must match configuration, record IDs and UTC instants must be unique, and timestamps must be strictly increasing. Duplicate IDs, equal instants, and overlapping batches that create either conflict fail the run; records are not silently deduplicated or replaced.

The existing lag, change, and rolling formulas remain prior-only. Feature engineering converts each timestamp to the configured farm timezone for flock-age dates. Warm-up rows remain missing and are handled by the existing trained imputer when usable values exist. If a whole model feature column is missing, existing inference validation rejects the input; no observations are fabricated.

Feature engineering and inference run over the complete combined input. The service verifies prediction identities, filters output to the target record IDs, and requires exactly one prediction per target observation before persistence. Historical records are never included in the prediction artifact.

## Run lifecycle and storage

Each run is stored under the configured processed area:

```text
processed/
  prediction_runs/
    {run_id}/
      metadata.json
      predictions.json
```

`metadata.json` records schema version, canonical run and ingestion IDs, farm/flock IDs, target source ID, history source IDs, status and UTC lifecycle timestamps, model version, feature contract version, target/history/prediction counts, the exact verified configuration snapshots, requesting user ID and idempotency key (stored internally), and sanitized failure information. Public API responses omit the internal requester and idempotency fields.

`predictions.json` contains only target predictions and the run ID/count. Each prediction contains record ID, farm ID, flock ID, timestamp, anomaly flag/label, anomaly score, and model version.

Prediction retrieval validates the artifact schema, unique ordered target IDs, target farm/flock and timestamp correspondence, model version, finite score, supported label (`normal` or `anomaly`), and consistency between label and anomaly flag. Missing, malformed, duplicate, extra, or inconsistent rows fail closed as unavailable; they are not repaired or returned.

The normal transition is `pending → running → completed`; processing or persistence errors transition to `failed`. `LocalFileStorage.atomic_write_bytes()` atomically replaces one file at a time. Prediction content is written before final completed metadata. There is no claim of a multi-file transaction. If the process stops after writing predictions but before completion metadata, startup recovery marks the pending/running run failed. Retrieval only returns prediction rows for completed runs. Completed runs are not overwritten.

The service serializes run creation and processing with an in-process lock. An idempotency key is scoped to the authenticated user and found by scanning run metadata. The same key and ingestion returns the existing run; the same key with a different ingestion returns `409`. A deliberate retry after failure needs a new key and creates a new run. This is safe for one application process; multiple worker processes or shared concurrent writers are not supported by this file-based lock.

## API contract

All routes use the existing `/api/v1` prefix and bearer authentication.

### Start a run

```http
POST /api/v1/prediction-runs
Idempotency-Key: client-generated-key
Content-Type: application/json
```

```json
{"ingestion_id": "canonical-accepted-ingestion-uuid"}
```

A newly created run returns `201`; replay of the same idempotent request returns `200`. Both return run metadata. Processing/config/model failures are persisted and returned as a run with `status: "failed"`; invalid/unknown ingestion and authorization failures are HTTP errors. Empty accepted batches return `422`. Viewer roles cannot initiate a run.

### Find the latest run for an ingestion

```http
GET /api/v1/prediction-runs/by-ingestion/{ingestion_id}
```

Returns the newest run metadata for that ingestion, or `404` if none exists. This lets the frontend distinguish no run from a previous run after navigation or reload.

### Retrieve a run or its predictions

```http
GET /api/v1/prediction-runs/{run_id}
GET /api/v1/prediction-runs/{run_id}/predictions
```

All reads are farm-scoped. Unknown and cross-farm run IDs are concealed as `404`. Prediction retrieval returns `409` until status is completed and fails closed if stored target identity/count or prediction identities do not match the accepted ingestion. Corrupt run or artifact data is unavailable rather than partially exposed.

## Frontend behavior

Farm Monitoring exposes processing for a selected nonempty accepted ingestion and does not offer synthetic sources. It loads the latest run for the selected ingestion, shows no-run, processing, completed, failed, and results-unavailable states, and renders results only after run metadata and prediction retrieval succeed. Farm admins and operators can start/retry; viewers see results but cannot start processing. The results show target/prediction counts, model version, creation time, labels, and scores with an explicit non-probability explanation.

## Failure and operational behavior

- Missing or invalid configuration, unavailable history, invalid feature input, unavailable model, or inference/persistence errors produce a failed run with a stable code and safe message where run creation succeeded.
- A broiler flock's configuration remains loadable, but the current layer-only prediction capability records a failed run with a safe `unsupported_flock_type` failure before history/feature processing or model inference.
- Raw CSV, stack traces, environment variables, secrets, and filesystem paths are not stored in run failure data.
- Existing model artifact version and feature contract version are included in run metadata. No model training or threshold change occurs.
- Run creation is synchronous within a FastAPI worker. The frontend waits up to two minutes for the request and can poll metadata if it observes a pending/running response. Large imports can occupy a worker for the duration.
- The processed file store has no multi-file transaction, distributed lock, retention policy, or multi-process idempotency guarantee. Deploy this workflow with one application process.
- Historical inclusion is based on event timestamps, not ingestion creation time; ingestion metadata has no accepted-at timestamp. A later backfill with earlier event times may affect a deliberately new run. Duplicate/overlap conflicts fail rather than applying an unapproved correction policy.
- IANA timezone availability depends on the host timezone database. Asia/Kolkata works in the verified current Windows environment.
- Frontend tests use Node's built-in test runner and cover the API client and pure presentation-state helper. The repository has no installed React component-test renderer/library, so component-level interaction tests are not available without adding a dependency; none was added.

## Verification commands

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\backend
```

From `frontend/`:

```powershell
npm run build
npm run lint
node --experimental-strip-types --test tests/*.test.ts
```

The integrated Production & Anomalies, investigation, incident, notification, and audit workflows are documented in [Phase 07 MVP response workflows](phase07_mvp_response_workflows.md).
