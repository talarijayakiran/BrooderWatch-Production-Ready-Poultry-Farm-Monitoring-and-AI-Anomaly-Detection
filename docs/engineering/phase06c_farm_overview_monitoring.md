# Phase 06C — Farm Overview and Monitoring

## Status and scope

Phase 06C adds read-only farm, flock, and observation APIs and connects the
existing `/app/overview` and `/app/monitoring` routes to those APIs. The pages
show stored records with source and time context. They do not simulate sensors,
calculate a farm health score, classify risk, or interpret poultry health.

The implementation uses only the configured base observation CSV and accepted
CSV ingestions already stored by the backend. It does not read the expanded
benchmark, model artifacts, generated feature data, or model predictions as
farm-monitoring observations.

## Source discovery and provenance

The reader uses `Settings.storage_root` and recognizes these sources:

| Source | Discovery and validation | Provenance returned |
|---|---|---|
| Configured base observations | The fixed `raw/layer_observations.csv` source is included only when the dataset manifest and farm/flock configuration explicitly mark it synthetic and their identifiers agree. Each row must match that configured farm, flock, and placement date. | `provenance: "synthetic_dataset"`, `synthetic: true`; labelled as demonstration data, not real measurements. |
| Accepted CSV ingestion | Reads the server-written `processed/ingestions/<uuid>/metadata.json` and the fixed `validated.csv` path only when status is `accepted`. Rejected ingestions are excluded. The original upload and user-supplied filename are not read by this API. | `provenance: "csv_import_unverified"`, `synthetic: null`; labelled “source not verified; may be synthetic.” |

No provenance is inferred from an identifier prefix or a CSV filename. Imported
flock type is unknown because ingestion metadata does not establish it. The
backend reports a configured flock type only when the trusted synthetic
configuration supplies `layer` or `broiler`.

All current base observations are synthetic. The expanded benchmark is a
separate evaluation/reproducibility asset and is intentionally not shown as
farm-operational data. There is no live sensor integration.

If no usable source is available, requests return HTTP 503 rather than
success-shaped empty data. Invalid or unreadable source files also return a
sanitized 503. A configured base source containing a valid header and no rows
is different: its configured farm/flock remains discoverable and its
observations endpoint returns HTTP 200 with an empty page.

## Read API

All routes are under the configured API prefix (currently `/api/v1`).

### `GET /api/v1/farms`

Returns `{"farms": [...]}`. Each farm has `farm_id`, `display_name`,
`source_count`, and `observation_count`. The counts are source/catalog counts;
they are not farm-performance measurements.

### `GET /api/v1/farms/{farm_id}/flocks`

Returns `farm_id` and `flocks`. Each flock includes `flock_id`, optional
configured `flock_type`, optional `placement_date`, counts, and its available
`sources`. A source includes a stable source ID, safe display label,
provenance, synthetic status, observation count, and first/last source
timestamps (null for a configured empty source). It contains no local path or
uploaded filename.

### `GET /api/v1/farms/{farm_id}/observations`

Required query parameter: `flock_id`.

| Query | Meaning and bounds |
|---|---|
| `source_id` | Optional source selector. When omitted, the API can return records from all sources attached to the flock. The UI requires explicit source selection when there is more than one source, avoiding accidental mixing of separate imports. |
| `start_date`, `end_date` | Optional inclusive calendar-date boundaries, applied to each stored timestamp's own offset/calendar date. `start_date` must not be after `end_date`. |
| `sort` | `asc` or `desc`; defaults to `desc`. Ordering uses the UTC instant, then source ID and record ID for deterministic ties. |
| `limit` | 1–200; defaults to 50. |
| `offset` | 0–10,000; defaults to 0. |

The response contains the selected identity/filter values, pagination metadata,
`total_count` for all matching records, and `observations`. The response record
has the validated 24-column primary observation contract plus `source_id`,
`provenance`, and `synthetic`. Data is streamed from CSV sources; only the
bounded requested page is held for ordering/pagination.

The 24 primary record fields and response types are:

| Group | Fields |
|---|---|
| Identity and time | `record_id: string`, `farm_id: string`, `flock_id: string`, `recorded_at: ISO-8601 offset timestamp`, `placement_date: YYYY-MM-DD` |
| Integer counts | `live_birds`, `mortality_count`, `sick_bird_count`, `eggs_collected`, `broken_eggs`, `dirty_eggs` (JSON integers) |
| Numeric measurements | `activity_level`, `indoor_temp_avg_c`, `indoor_temp_max_c`, `indoor_humidity_avg_pct`, `indoor_humidity_max_pct`, `ammonia_ppm`, `water_litres`, `feed_kg`, `average_egg_weight_g`, `outdoor_temp_c`, `outdoor_humidity_pct`, `rainfall_mm`, `wind_speed_kmh` (JSON numbers) |

The three provenance fields are `source_id: string`,
`provenance: "synthetic_dataset" | "csv_import_unverified"`, and
`synthetic: true | null`. The request shape is
`GET /api/v1/farms/{farm_id}/observations?flock_id={flock_id}&source_id={source_id}&limit=20&sort=desc`.

### Error and empty behavior

| Case | HTTP status | Response detail |
|---|---:|---|
| No usable source / malformed configured source | 503 | `Farm observation data is unavailable` |
| Unknown farm | 404 | `Farm was not found` |
| Unknown flock | 404 | `Flock was not found` |
| Flock/source belongs to another selected farm/flock | 422 | `The flock does not belong to the selected farm` |
| Unknown source ID | 404 | `Observation source was not found` |
| Invalid ID/query/date range | 422 | `Observation query is invalid` (or FastAPI's parameter validation response) |
| Valid source and flock with no matching observations | 200 | `total_count: 0`, `observations: []` |

No source paths, raw provider data, or internal parsing details are returned.
These routes are read-only and currently unauthenticated, consistent with the
existing Phase 06 backend. They must not be exposed as a private production
farm-data service until Phase 07 authorization is implemented.

## Measurement and aggregation semantics

Every displayed measure is copied from one validated observation record and is
shown with its record timestamp. The overview's “latest” is the first record
from a descending timestamp query; it is not a calculated daily or farm-wide
summary.

| Source fields | Displayed units | Interpretation boundary |
|---|---|---|
| `indoor_temp_avg_c`, `indoor_temp_max_c`, `outdoor_temp_c` | °C | Source fields retain their average/maximum labels; no cross-record average is calculated. |
| `indoor_humidity_avg_pct`, `indoor_humidity_max_pct`, `outdoor_humidity_pct` | % | Source values only. |
| `ammonia_ppm` | ppm | Source value only; no safety classification or threshold is configured. |
| `live_birds` | birds | Recorded count only; no population reconciliation is performed. |
| `mortality_count`, `sick_bird_count` | birds | Recorded counts only. Period and cumulative semantics are unresolved; no sum, rate, or trend is calculated. |
| `water_litres`, `feed_kg` | L, kg | Recorded volume/mass only. Period and per-bird basis are unresolved; no normalization, average, or abnormality classification is calculated. |
| Egg fields | eggs, g | Shown only for a flock whose configured type is explicitly `layer`. The collection period remains unspecified; no rates or production percentage are calculated. Broiler flocks do not show layer metrics. |
| `rainfall_mm`, `wind_speed_kmh` | mm, km/h | Outdoor source values; kept visually separate from indoor readings. |

There is deliberately no `opening_birds` field, mortality-rate formula,
reconciliation rule, farm-specific risk threshold, or health score. The
unresolved Phase 00 population/period decision remains unresolved.

## Frontend behavior

- Overview and monitoring fetch the farm and flock catalog, then request the
  selected source's latest record or paginated observations.
- Farm, flock, and source selectors contain API-returned values only.
- When a flock has multiple sources, the UI asks the operator to choose one
  before displaying observations. Separate imports are not silently combined.
- Monitoring separates Environment (indoor and outdoor), Flock, and Resources.
  It includes inclusive date filters and bounded previous/next pagination.
- Empty, loading, API-unavailable, and request-error states are distinct.
- Synthetic data is prominently labelled. Imported data is described as
  unverified and potentially synthetic.
- Dates are rendered in the browser's local timezone with the timezone
  abbreviation shown. API date filters use the original timestamp's calendar
  date, not the browser-converted date.
- The Vite development server proxies `/api` to
  `BROODERWATCH_API_PROXY_TARGET`, defaulting to FastAPI's conventional local
  address `http://127.0.0.1:8000`. Set that non-frontend-prefixed environment
  variable when the backend listens elsewhere. This is development routing
  only; it adds no backend CORS policy or deployed reverse proxy.
- The top bar accurately indicates that farm selection is page-specific. The
  two pages maintain their own selector state; no cross-page global farm
  context is claimed.

The production frontend uses the relative `/api/v1` API base configured by the
existing API client. No Gemini key, provider credential, or backend secret is
included in frontend configuration or responses.

## Verification

Focused API tests cover accepted/rejected source discovery, synthetic and
unverified provenance, farm/flock discovery, source selection, date filtering,
ordering, pagination, empty pages, unknown farms/flocks/sources, invalid
relationships, missing sources, fail-closed invalid base observations, and the
absence of a calculated mortality rate.

| Check | Actual result |
|---|---|
| `python -m pytest tests/backend/test_observations.py -q` | 12 passed. |
| `python -m pytest tests/backend -q` | 177 passed, 1 skipped. |
| `python -m pip check` | No broken requirements found. |
| `npm run build` in `frontend/` | Passed; TypeScript check succeeded and Vite built 49 modules. |
| `npm run lint` in `frontend/` | Passed with no diagnostics. |
| Pylance workspace diagnostics | No diagnostics. |
| `git diff --check` | Exit code 0; Git emitted only LF-to-CRLF working-copy warnings for frontend files. |
| Local API/browser smoke | Health and farm discovery returned successfully through the Vite proxy. Overview rendered the declared synthetic source. Monitoring rendered Environment, Flock, Resources, and history; the inclusive May 1–2, 2025 filter returned 2 stored rows, pagination advanced to rows 21–40 of 215, and a 320px viewport had no horizontal overflow. |

The backend tests ran with the workspace-selected `.venv` interpreter, Python
3.13.4. The repository's locked Python 3.12.9 runtime was not separately
validated in this task. The local browser smoke test used only the configured
synthetic dataset and made no external provider calls.

## Limitations and deferred work

- Authentication, authorization, tenant isolation, and role-based access are
  not implemented.
- Accepted CSV imports cannot be classified as synthetic or real from current
  persisted metadata; they remain explicitly unverified.
- Source discovery scans stored CSVs on each request. It streams row data and
  bounds page memory, but a durable index/cache is deferred until storage
  volume and refresh semantics are approved.
- No sensor ingestion, live refresh, alerting, risk classification, anomaly
  overlay, trend aggregation, mortality rate, incident workflow, or
  equipment-control behavior is implemented here.
- The unapproved mortality denominator/period/reconciliation contract remains
  a prerequisite for any future mortality-rate feature.
