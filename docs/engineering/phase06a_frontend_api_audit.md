# Phase 06A — BrooderWatch Frontend and API Contract Audit

## Scope and evidence

This is a read-only audit of the repository's current source and tests, prepared as the Phase 06A implementation blueprint. It does not assert that a planned feature is deployed or that an endpoint was exercised during this audit. The attached investigation response example is not treated as an authoritative schema; the Pydantic models and FastAPI routes are the contract.

The root `.env` file was present in the workspace but was not opened or copied. No live Gemini, AWS, or other external requests were made. No application server or test suite was run for this documentation-only audit.

## 1. Executive summary

- The backend has **eight implemented HTTP operations**: health/root, CSV ingestion and ingestion-result retrieval, model status and metadata, model predictions, and Gemini investigation.
- The frontend is an untouched React/Vite/TypeScript starter: one counter-and-links component, starter CSS and Vite assets. There are no product pages, router, API client, frontend tests, or API-origin configuration.
- Authentication, farm/flock management, observation browsing, analytics aggregation, incident management, notification delivery, and conversational AI are **not implemented**.
- The investigation endpoint has a real strict request/response contract, Gemini provider handling, evidence-ID validation, bounded retries/fallback, and controlled error responses. It has no persistence or history. It can only analyze observations supplied in that request.
- The existing data is explicitly identified by its manifests as synthetic. Neither the model nor its evaluation should be represented as validated on real farms.
- The approved AWS/Compose/Nginx architecture is a **target only**. No Docker, Nginx, Terraform, AWS SDK integration, or deployment manifest was found in the repository.
- The README's claims of implemented deterministic risk scoring and a Docker/AWS-built product exceed the current source evidence: risk is explicitly `insufficient_configuration`, and deployment artifacts/integrations are absent.
- A useful but limited frontend can be built around upload results, model status/metadata/predictions, and manually supplied investigation input. A complete farm command center, history browser, real login, and incident workflow cannot be truthfully delivered from the present API.

## 2. Repository structure relevant to Phase 06A

Current product and implementation areas:

```text
.cursor/rules/                  Project execution rules
backend/
  app/
    core/                       Settings, logging, generic exception handler
    services/                   CSV ingestion, file storage, features, ML, risk, investigation
    main.py                     FastAPI application and all current routes
  scripts/                      Dataset, feature, model, and evaluation scripts
  requirements.txt
  requirements-dev.txt
data/
  raw/ labels/ processed/       Base synthetic dataset and derived data
  configs/                      Synthetic farm/flock configuration
  evaluation/                   Evaluation outputs
  benchmarks/expanded_v1/       Expanded synthetic benchmark and manifests
  uploads/                      Local runtime upload area (may be created at runtime)
docs/
  architecture/
  engineering/
  project-management/
frontend/
  src/                          App.tsx, main.tsx, starter CSS, starter assets
  public/
  package.json, package-lock.json, Vite/TypeScript/Oxlint configuration
models/                         Local Isolation Forest artifact
tests/backend/                  Backend unit and API tests
README.md
.gitignore
```

The repository root also contains `.env` and local review text files. The `.gitignore` excludes `.env` and `/phase*_*.txt`; do not expose or add environment secrets to browser configuration. The Git status check before creating this report showed branch `main` and no pre-existing status entries. This report is the only file created for the audit.

## 3. Existing frontend status

### Stack and scripts

`frontend/package.json` declares React 19, React DOM 19, Vite 8, and TypeScript 7, with npm evidenced by `package-lock.json`. The available scripts are:

| Script | Declared behavior |
|---|---|
| `npm run dev` | Vite development server |
| `npm run build` | `tsc -b` followed by `vite build` |
| `npm run lint` | Oxlint |
| `npm run preview` | Vite preview server |

There is no frontend test script or declared frontend test runner. No build or lint command was run in this audit.

### UI and integration

`src/App.tsx` renders Vite/React branding, a counter, template links, and a starter hero image. `src/main.tsx` mounts that single component under React StrictMode. `App.css` and `index.css` contain starter styles, including a purple accent and an OS dark-mode override; they do not implement the approved Forest Green / Warm Ivory / Teal product system.

No product router, API client, API error layer, `import.meta.env` API origin, product component/page structure, or frontend tests were found. `vite.config.ts` only installs the React plugin; it does not proxy API calls. The app adds no CORS middleware. A separate local Vite origin therefore needs an approved dev proxy or narrowly configured backend CORS before browser-to-API integration.

## 4. Implemented backend endpoint inventory

All current route decorators are in `backend/app/main.py`; there are no separate API router modules. No endpoint in this table implements authentication or authorization.

| Method and exact path | Purpose and request | Response and validation | Persistence / frontend use / status |
|---|---|---|---|
| `GET /` | Application name, version and status; no request body. | `{"name": string, "version": string, "status": "ok"}`. | No persistence. Useful as a minimal service identity check. |
| `GET /api/v1/health` | Application status and version; no request body. | `{"status": "ok", "application": string, "version": string}`. This is not a dependency/readiness check for Gemini or the model. | No persistence. Useful for the application shell's service state, not for claiming all subsystems are ready. |
| `POST /api/v1/ingestions` | `multipart/form-data` with required upload field `file`. Filename must end in `.csv`. Default upload limit is 10 MiB. | `201` for accepted batch; `422` for rejected validation; `413` if over the configured size; `415` for a non-CSV filename. Returns `metadata` and `validation`. CSV must contain all 24 `PRIMARY_COLUMNS`, in exact order, with no missing or extra headers. All values are required/nonblank; timestamps must include an offset; identifiers, counts, finite numeric values, allowed ranges, within-file identity consistency, and duplicate record IDs are checked. Batch acceptance is all-or-nothing. | Writes original upload, validated CSV (empty on rejected batch), metadata and validation JSON under local storage. This is the only currently supported data-import UI action. The response does not return accepted observation rows. |
| `GET /api/v1/ingestions/{ingestion_id}` | Retrieves an ingestion result by UUID; no query/body. | `200` with `{"metadata": ..., "validation": ...}`; invalid UUID or missing result is mapped to `404`. The response contains counts/reasons, not the uploaded observations. | Reads local stored JSON. Can support a result/validation detail view, not a farm record browser. |
| `GET /api/v1/model/status` | Model readiness; no query/body. | `200` with `status: "ready"`, `model_version`, and `feature_count`. Returns `503` if the model artifact is missing or invalid. | Reads the loaded local model bundle. Suitable for a model-status indicator; not evidence of current farm-data freshness. |
| `GET /api/v1/model/metadata` | Model metadata; no query/body. | `200` with selected metadata keys: `model_version`, `model_type`, `feature_count`, `model_configuration`, `random_seed`, `threshold_behavior`, `preprocessing`, `training`, and `evaluation`. Returns `503` if no valid model is loaded. | Reads the model bundle metadata. No explicit response Pydantic model is declared. |
| `GET /api/v1/model/predictions` | Returns predictions for all rows in the local `processed/processed_features.csv`; no query/body or date/pagination filters. | `PredictionBatchResponse`: `model_version`, `prediction_count`, and `predictions[]`. Each prediction has `record_id`, `farm_id`, `flock_id`, `recorded_at`, `is_anomaly`, `anomaly_label`, `anomaly_score`, and `model_version`. Returns `503` if model/data are unavailable, `422` for invalid processed features. The score is an Isolation Forest decision-derived score, **not** a probability or farm-risk percentage. | Reads local processed features and the loaded model; computes predictions per request. A basic prediction table is possible, but no time series, detail record, or evidence lookup is exposed. |
| `POST /api/v1/investigations` | JSON request body declared as `InvestigationRequest`; maximum body size is 64 KiB. See the exact contract below. | `InvestigationResponse`; response model is declared. Invalid request validation is `422`; request over limit is `413`. Provider errors are controlled as described below. | Does not persist the investigation. Sends the request's evidence context to Google Gemini when usable recent evidence and a configured credential are present. A response can support an investigation report, but there is no history or incident creation. |

The OpenAPI test in `tests/backend/test_investigation.py` checks the investigation request body and schema reference. That test was inspected but not run as part of this audit.

### CSV response shape

The ingestion response is an object containing:

- `metadata`: ingestion UUID, accepted/rejected status, safe display filename, storage-relative filenames, total/accepted/rejected row counts, and warning count.
- `validation`: counts, warning count and warnings, policy notes, file errors, and rejected-row reasons (`row`, optional `field`, `code`, and safe `message`).

The `GET` retrieval endpoint returns the same metadata and validation structure. It does not retrieve the source or validated row values through an API route.

## 5. Investigation request, response, and provider contract

### Request: `InvestigationRequest`

The root request has `farm`, `flock`, `recent_observations`, optional `historical_observations`, and `anomaly`. Extra fields are forbidden.

| Model / field | Required / allowed values | Validation notes |
|---|---|---|
| `farm.farm_id` | Required string, 1–128 chars. | Identifier pattern is ASCII letters/digits plus `.`, `_`, `:`, `-`; timezone is optional and, if supplied, must be an IANA zone. |
| `flock.flock_id` | Required string, 1–128 chars. | Same identifier pattern. |
| `flock.flock_type` | Optional `"layer"` or `"broiler"`. | No backend validation prevents layer-specific measurements from being supplied for a broiler. |
| `flock.placement_date` | Optional date. | No opening-bird denominator is included. |
| `recent_observations` | Required list, 1–20 items. | Each item requires unique valid `record_id`, offset-aware `recorded_at`, and `measurements`. |
| `historical_observations` | Optional list, default empty, max 20. | If supplied, timestamps must be chronological and predate the first recent observation. |
| `observation.measurements` | Required dictionary with values `number or null`. | Allowed keys: `live_birds`, `mortality_count`, `sick_bird_count`, `activity_level`, `indoor_temp_avg_c`, `indoor_temp_max_c`, `indoor_humidity_avg_pct`, `indoor_humidity_max_pct`, `ammonia_ppm`, `water_litres`, `feed_kg`, `eggs_collected`, `average_egg_weight_g`, `broken_eggs`, `dirty_eggs`, `outdoor_temp_c`, `outdoor_humidity_pct`, `rainfall_mm`, and `wind_speed_kmh`. Values must be finite or null. Unsupported measurement names are rejected. |
| `anomaly.is_anomaly` | Required boolean. | Supplied model result. |
| `anomaly.anomaly_score` | Required finite number. | Must not be presented as a probability or farm-risk score. |
| `anomaly.model_version` | Required non-empty string, max 128 chars. | Carries model identity supplied with the investigation. |

All observation record IDs must be unique across both cohorts; each cohort's timestamps must be sorted and unique. The request contract has no explicit provenance field indicating synthetic, manually entered, imported, or sensor origin.

### Response: `InvestigationResponse`

The response requires `investigation_id`, `farm_id`, `flock_id`, `investigated_at`, `status`, `evidence_provenance`, `summary`, `summary_evidence_ids`, `observed_abnormal_conditions`, `evidence`, `historical_comparisons`, `hypotheses`, `recommended_checks`, `data_quality_warnings`, `unknowns`, `limitations`, `risk_assessment`, `model_provider`, and `model_name`. Extra fields are forbidden.

- `status`: `"completed"` or `"insufficient_evidence"`.
- `evidence_provenance`: `"user_supplied_observations"`; this is not a complete origin/provenance taxonomy.
- Each `evidence` item includes deterministic evidence ID, record ID, timestamp, measurement, value, unit, and `"recent"`/`"historical"` source.
- Each historical comparison includes measurement, current value, historical mean, difference, historical sample count, and unit.
- Each hypothesis includes an allowed category, non-empty statement, and evidence IDs. Each recommended check includes a non-empty instruction and evidence IDs.
- The risk assessment currently returns `status: "insufficient_configuration"`, `score: null`, and a rationale that no authoritative farm-specific thresholds are configured.
- The response identifies `model_provider` and `model_name`; when no usable recent measurements exist, the provider is not invoked and `model_provider` is `"not_invoked"`.

The service constructs evidence from non-null supplied measurements. Citations are checked against the exact generated evidence IDs; unavailable references fail the investigation. Strict extra-field, non-empty field/array, enum, medical-language, and equipment-control validations remain in the current models. The system prompt prohibits diagnosis, treatment/medication advice, invented thresholds/readings/history, and equipment control; the service also applies safety validators to generated text.

### Gemini behavior and error handling

The implementation uses Google Gemini only. Current Settings defaults are primary `gemini-3.8-flash`, fallback `gemini-3.5-flash-lite`, a 20-second timeout, and bounded output tokens. The API key is loaded through Settings as a secret; it is passed from the route into `investigate()` and is not part of the request or response.

The service uses the SDK's raw-response interface for successful interactions, then separately validates generated text against `GeneratedInvestigation`. It performs up to two bounded transient retries for primary model HTTP 500/502/503 failures, observes a provider `Retry-After` header when possible, and attempts the fallback once if the primary transient retries are exhausted and request time remains. It does not retry permanent client errors or validation failures. The response identifies the selected primary or fallback model.

Controlled application status mapping currently includes:

| Condition | Application HTTP status |
|---|---:|
| Missing or invalid Gemini credentials / provider configuration or exhausted transient provider availability | `503` |
| Provider rate limit (`429`) | `429` |
| Provider timeout / request budget expired | `504` |
| Provider connection failure | `502` |
| Other provider errors, malformed provider response, invalid generated schema, or invalid evidence references | `502` |

Investigation content is not persisted. Submitting the endpoint transmits request-derived farm/flock context and evidence to the external Google Gemini provider. Production privacy/consent and retention decisions must be settled before real farm observations are submitted.

## 6. Authentication, incidents, and notifications

### Authentication and authorization

No login, user, password-verification, token creation/refresh, logout, role, or authorization route or service was found. None of the eight endpoints has a user-authentication dependency. `PyJWT` and `pwdlib[argon2]` appear in backend requirements, but dependencies alone do not implement authentication. **A real login page is blocked; do not make a client-only or demo login appear authenticated.** Implement the approved identity contract in Phase 07 before enabling authenticated product pages.

### Incidents and notifications

No incident persistence, incident ID/priority, recipient model, notification sender/delivery confirmation, acknowledgement, resolution, audit history, or response-SLA API is implemented. No UI may display an alert as delivered or a countdown/SLA as real. The required internal “Incidents & Alerts” section of Page 05 is **blocked pending Phase 07 contracts and implementation**.

## 7. Data availability and provenance

### Available observation fields

The CSV primary schema has 24 columns: identifiers and dates (`record_id`, `farm_id`, `flock_id`, `recorded_at`, `placement_date`); flock counts (`live_birds`, `mortality_count`, `sick_bird_count`); activity (`activity_level`); indoor conditions (`indoor_temp_avg_c`, `indoor_temp_max_c`, `indoor_humidity_avg_pct`, `indoor_humidity_max_pct`, `ammonia_ppm`); resources (`water_litres`, `feed_kg`); layer production (`eggs_collected`, `average_egg_weight_g`, `broken_eggs`, `dirty_eggs`); and outdoor weather (`outdoor_temp_c`, `outdoor_humidity_pct`, `rainfall_mm`, `wind_speed_kmh`).

Important limitations:

- Outdoor weather fields are measurements of outdoor conditions, not shed conditions. There is no separate external weather API.
- No CO2, ventilation status, feed quality, litter/bedding quality, broiler body-weight, or growth metric is in the current primary observation/API measurement contract.
- `mortality_count` exists but `opening_birds` does not. The dataset manifest explicitly records the opening-bird denominator and mortality formula as unresolved. Do not compute or display a mortality rate.
- Egg fields exist in the shared primary CSV schema, but they are layer-production fields. Do not show them for broilers or infer broiler-specific metrics. The API does not enforce flock-type-specific field constraints.
- A placement date exists in source fields and as an optional investigation context. This does not make flock age an API result or authorize an unverified age calculation in the UI.
- No API returns observations, date-filtered history, aggregated trends, latest-reading freshness, missing-data statistics per farm, or prediction-to-observation details.
- Model predictions include record identity and timestamp, but not the source measurements used for that record. There is no endpoint to look up that record.
- CSV validation supports all-or-nothing batch ingestion. Retrieval exposes validation/metadata only; it cannot feed accepted stored rows directly into the investigation endpoint.
- Investigation provenance identifies only that the data was user-supplied. The backend does not distinguish synthetic, manual, CSV-imported, external-weather, or sensor data.
- No physical sensor integration or live sensor feed was found.

### Synthetic data and model claims

`data/dataset_manifest.json` marks the base dataset synthetic and names `backend.scripts.generate_dataset` as its generator. The expanded benchmark generation configuration and farm/flock manifests also state that observations are synthetic. The current workspace contains raw, labels, processed and evaluation datasets, plus the local model artifact; these are reproducibility/demo assets, not real-farm records. No real farm measurements were identified in the manifests inspected.

UI copy and charts must visibly label these results as synthetic demonstration data when that is the data source. Synthetic labels describe generator-assigned scenarios, not veterinary diagnoses or causal ground truth. Do not claim real-farm ML validation, production risk prediction, or field performance.

## 8. Five-page product-to-API mapping

The page names below are the approved product structure, not existing routes or implemented screens.

| Page | Existing endpoint(s) and available fields | Current readiness and honest UI scope |
|---|---|---|
| **01 — Login / Welcome** | No authentication endpoint. `GET /api/v1/health` is not authentication. | **BLOCKED** for real login/session. A welcome/brand layout can be designed, but do not submit credentials to a fake local form or show a logged-in state. Phase 07 is a dependency. |
| **02 — Farm Overview** | `GET /api/v1/model/status`, `/model/metadata`, `/model/predictions`; CSV ingestion endpoints. No farm/flock or summary endpoint. | **PARTIALLY READY** for model readiness/metadata and, where data is available, a prediction count. Farm identity, latest observation, freshness, KPI totals, risk score, recent investigation, and source breakdown are unavailable. Do not fabricate them. |
| **03 — Farm Monitoring** | `POST /api/v1/ingestions`, `GET /api/v1/ingestions/{ingestion_id}`. Available CSV validation fields/counts, plus the primary schema listed above. | **PARTIALLY READY** for CSV upload, accepted/rejected status, and row-level validation feedback. Indoor/outdoor observations, time filtering, record details, and history cannot be rendered from existing API responses. No CO2/ventilation/feed-quality/bedding panels. |
| **04 — Production & Anomaly Analytics** | `GET /api/v1/model/status`, `/model/metadata`, `/model/predictions`. The prediction output carries IDs, timestamp, classification, score, and model version. | **PARTIALLY READY** for a prediction table and model metadata. No trends, date filters, observation measurements, anomaly evidence drill-down, or actual history API. Layer production fields are not returned by the prediction endpoint; all egg analytics require layer-only support and usable observations. Never represent score as percentage/probability/risk. |
| **05 — AI Investigation & Response** | `POST /api/v1/investigations` with the exact request above. Response includes summary, evidence/citations, comparisons, hypotheses, checks, warnings, unknowns, limitations, risk status, and actual provider/model. | **PARTIALLY READY** for an investigation built from manually entered, verified observations. It cannot automatically load an uploaded CSV or selected anomaly, save a report, create an incident, or show notification delivery. Show `insufficient_configuration` as-is; do not invent risk. |

The required incidents/alerts section belongs inside Page 05 but is **BLOCKED** until Phase 07. The separate conversational assistant remains **DEFERRED** and is not one of these five pages.

## 9. Proposed frontend architecture and dependency assessment

Keep the approved React/Vite/TypeScript single-page frontend and the FastAPI modular monolith. Do not add a separate backend service or a client-side domain database.

Suggested implementation organization (proposal only):

```text
frontend/src/
  app/                 Route table, application shell, guarded-page boundary
  pages/               The five approved page compositions
  features/            Ingestion, model/predictions, investigation UI
  components/          Reusable cards, tables, forms, alerts, empty/loading states
  api/                 Typed fetch functions and HTTP/error handling
  styles/              Design tokens and shared responsive styles
```

Use the approved tokens: Forest Green `#173D35`, Warm Ivory `#F5F4EC`, Teal `#218C83`, Harvest Amber `#E2A33B`, Signal Red `#B94B45`, and Mist Neutral `#E8ECE8`. Enforce consistent loading, empty, validation, unavailable, and success states; accessible labels/focus/contrast; responsive layouts; and explicit synthetic-data/provenance labels.

| Candidate | Recommendation for MVP | Reason |
|---|---|---|
| React + Vite + TypeScript | Keep existing stack. | Already configured and aligned with the approved decision. |
| React Router | Add only when Phase 06 implementation is authorized. | Five distinct pages and direct navigation justify a route table; no router currently exists. A login route must not be presented as authenticated before Phase 07. |
| Tailwind CSS | Not required for the first implementation. | Current CSS is sufficient for a small, token-based design system; adding a styling framework is optional, not an API requirement. |
| Recharts | Defer until a historical/aggregation contract exists. | Current predictions are a batch without timeseries/filtering or observation detail. Charts now would encourage unsupported presentation. |
| Lucide React | Optional; do not add by default. | Consistent inline SVG or accessible text/icon treatment can meet MVP needs without a new dependency. |
| Typed API client | Implement a small typed `fetch` wrapper or generate types from OpenAPI once stable. | Centralize base URL, JSON/multipart handling, status mapping, and safe user-facing errors. No API client is present. Avoid exposing provider credentials through any `VITE_*` setting. |
| State/data-fetching library | Defer initially. | The supported API surface is small; use component/hook state until concrete caching/invalidation needs justify a dependency. |
| Frontend test tooling | Add as part of authorized frontend implementation. | No frontend tests exist; important form/error/contract states need tests before acceptance. |

Before making browser requests from the Vite development origin, choose an explicit same-origin proxy or allowlisted CORS policy. Production deployment may serve the built frontend and API behind the approved Nginx entry point, but that deployment is not present today.

## 10. Backend gaps and ownership

### Phase 07 dependencies

- Real user authentication, password verification, JWT/session issuance and lifecycle.
- Authorization/roles and consistent enforcement on every protected API route.
- Incident identity, severity/priority, evidence references, persistence, lifecycle, audit history, acknowledgement and resolution contracts.
- Notification recipient/channel, delivery result, failure/retry behavior, and truthful delivery status.
- Any SLA/response countdown contract; none currently exists.

### API decisions required before full Phase 06 page integration

These are gaps in the current interface, not permission to invent routes in Phase 06A:

- Read/query endpoint for accepted observation records and their provenance, including pagination/time-range/farm/flock filtering as owner-approved.
- Farm/flock selection and metadata source.
- How a stored CSV ingestion becomes the observation source for the dashboard and the investigation form.
- Prediction-to-observation/evidence lookup and anomaly-history behavior.
- Supported time-series and production aggregations, including explicit layer-only metrics and the unresolved opening-bird/mortality contract.
- A rule for synthetic/manual/imported/external-weather/sensor provenance and UI labeling.
- Whether `flock_type` and source measurements must be validated together for layer/broiler.
- Data retention, access, and consent/notice for farm observations sent to Google Gemini.

Until approved APIs exist, the frontend should use only explicit user-entered evidence for an investigation and only model response fields for predictions. It should not fabricate a local “backend” by inventing persisted records or KPI values.

## 11. AWS and deployment readiness

Approved documentation names Docker Compose, Nginx, AWS EC2, EBS, private S3, and CloudWatch as deployment targets. The architecture documentation explicitly says this is not a deployed system and that backup, IAM, secrets, TLS, observability and recovery details remain to be designed.

No Dockerfile, Compose file, Nginx configuration, Terraform file, AWS SDK dependency, S3/CloudWatch integration, or deployment workflow was found. Therefore:

- **Implemented AWS usage: none evidenced in repository code or deployment configuration.**
- **Planned only:** EC2, Compose, Nginx, EBS, private S3, CloudWatch.
- Do not describe the product as deployed on AWS or claim AWS integration in a demo.
- Phase 06 can target an API origin, but secret delivery, TLS, same-origin routing, production CORS, and health-check behavior depend on Phase 09 deployment decisions.
- Keep Gemini credentials server-side. Never place the API key in frontend source, client bundles, local storage, browser logs, or `VITE_*` variables.

## 12. Hackathon risk review

This project and its synthetic ML pipeline predate the event. The current source supports a credible **local synthetic-data demonstration** of CSV validation, model metadata/predictions, and (only if credentials/provider availability are independently arranged) the constrained investigation flow. This audit did not contact Gemini or verify a live provider request.

No AWS usage is implemented, so an AWS-use requirement is currently unmet by repository evidence. The Forest Green / Warm Ivory / Teal visual direction is not a winter/festive theme, and there is no winter context in the existing UI. Do not distort the product or manufacture a seasonal claim just to imply alignment.

Because the project predates the event, eligibility remains an organizer decision. The prior user-provided account of event rules is not an independently rechecked ruling. Ask organizers in writing whether an older project can qualify, what work must be newly built during the event, whether a pre-existing public repository is allowed, and what AWS usage counts. Do not alter Git history or misrepresent development dates. Keep engineering delivery separate from eligibility.

## 13. Recommended Phase 06B–06E sequence

This is a proposed sequence, not authorization to begin implementation.

| Step | Scope | Exit evidence / dependency |
|---|---|---|
| **06B — Frontend foundation and shell** | Establish the approved color/type/spacing tokens, responsive shell, five-page route structure, accessible common components, typed API boundary, and loading/empty/error states. Decide Vite-to-API dev proxy vs. allowlisted CORS. Keep login visibly non-functional until real Phase 07 auth exists. | Production build and frontend tests once implementation is approved; API client has no secret-bearing configuration. No fabricated farm data or fake login. |
| **06C — CSV ingestion and monitoring entry** | Integrate upload and ingestion-result retrieval; present exact accepted/rejected counts and safe validation details. Implement only observation panels for actual data the API returns. | Upload behavior covers `201`, `422`, `413`, `415`, and `GET` result. Full monitoring/history is gated on an approved observation-read API. |
| **06D — Overview and anomaly analytics** | Integrate model status, metadata, and prediction batch. Clearly distinguish anomaly score from risk; use explicit model/synthetic labels; avoid unsupported aggregate cards and charts. | Handle model/data `503` and invalid-data `422`; show only fields returned. Record-detail, timeseries, production trends, and mortality-rate views wait for their contracts. |
| **06E — Investigation report UI** | Build request input for verified recent/history observations; submit to the existing endpoint and render all response fields, citations, comparisons, risk status, actual model identity, and controlled errors. | Verify 413/422/429/502/503/504 states, evidence traceability and safety copy. Do not claim history, persistence, incidents, notifications, or auth. Real user identity and response workflow remain Phase 07. |

## 14. Risks, blockers, and unresolved questions

1. **No record-read API:** upload results cannot populate monitoring, overview metrics, historical comparisons, or investigation payloads automatically.
2. **No authentication:** production product access cannot be secured by the current API; Page 01 is blocked as a real login.
3. **No data provenance field:** the UI cannot reliably infer whether any record is synthetic, manual, imported, external, or sensor-provided from the current API alone.
4. **No mortality denominator:** the opening-bird decision is unresolved; never calculate mortality rate.
5. **Layer/broiler contract mismatch:** the CSV schema contains egg columns for every upload and lacks broiler body-weight/growth metrics; `flock_type` does not enforce measurement applicability.
6. **No trend/history API:** predictions are unfiltered batches; dashboards cannot safely create date-range trends or linked evidence.
7. **No incident/notification workflow:** Page 05 response actions await Phase 07.
8. **Browser integration:** Vite proxy/CORS is absent; select a restrictive development and production origin strategy.
9. **External AI data handling:** owner approval and user-facing disclosure are needed before transmitting real farm context to Gemini.
10. **Deployment and AWS:** no implementation exists; no AWS claim is supportable today.
11. **Demo and evaluation validity:** all identified dataset manifests say synthetic; no real-farm validation claim is supportable.
12. **No frontend tests:** frontend behavior and accessibility have no existing test evidence.
13. **Product-description drift:** the README advertises deterministic risk scoring and Docker/AWS delivery, while current risk code and deployment files do not substantiate those as implemented capabilities.

## 15. Readiness assessment

| Capability | Assessment | Evidence-based meaning |
|---|---|---|
| CSV upload and validation display | **READY** | Existing upload and result APIs expose file validation and counts. This does not include browsing accepted observations. |
| Model readiness and metadata display | **READY** | Existing model status/metadata routes expose readiness and model metadata when the local artifact loads. |
| Batch anomaly prediction display | **PARTIALLY READY** | Prediction list fields exist, but no filters, time-series, record detail, or linked measurement evidence exists. |
| Farm overview | **PARTIALLY READY** | Can show model/import states; farm/flock KPIs, latest reading, source and freshness are not provided. |
| Monitoring records/history | **BLOCKED** | No observation retrieval, date filter, or detail API. |
| Layer production analytics | **PARTIALLY READY** | Source columns exist, but there is no observation API/aggregation; metrics must be layer-only. |
| Broiler monitoring/analytics | **BLOCKED** | No broiler-specific body-weight/growth data and no type-aware measurement validation. |
| Real login and protected pages | **BLOCKED** | No auth route or authorization enforcement; Phase 07 required. |
| Gemini investigation report | **PARTIALLY READY** | Strict endpoint/response exists, but user must supply evidence; no persistence or import/prediction linkage. |
| Deterministic farm risk score | **BLOCKED** | Service explicitly reports `insufficient_configuration`; no thresholds are configured. |
| Incidents, acknowledgement, resolution, alerts | **BLOCKED** | No API or persistence; Phase 07 required. |
| Conversational AI assistant | **DEFERRED** | Explicitly out of current MVP scope. |
| Physical sensor ingestion and live readings | **DEFERRED** | No sensor integration or deployment requirement exists. |
| External weather integration | **DEFERRED** | Outdoor weather fields exist in the schema; there is no external weather service. |
| AWS deployment and operations | **BLOCKED** | Only target architecture is documented; Phase 09 implementation is absent. |

**Phase 06B readiness: PARTIALLY READY.** A design system, app shell, typed API boundary, and truthful service/model states can be built from the current stack. Data-heavy pages and real login cannot be completed without the listed API and Phase 07 dependencies.

## Evidence references

- [Backend routes and middleware](../../backend/app/main.py)
- [Settings and API configuration](../../backend/app/core/config.py)
- [CSV contract and persistence](../../backend/app/services/csv_ingestion.py)
- [Local file storage](../../backend/app/services/storage.py)
- [Prediction response and model contract](../../backend/app/services/anomaly_detection.py)
- [Investigation request, response, provider, and validation](../../backend/app/services/investigation.py)
- [Risk assessment](../../backend/app/services/risk_assessment.py)
- [Frontend manifest](../../frontend/package.json)
- [Frontend application starter](../../frontend/src/App.tsx)
- [Frontend entry point](../../frontend/src/main.tsx)
- [Frontend Vite configuration](../../frontend/vite.config.ts)
- [Backend endpoint and investigation tests](../../tests/backend/test_app.py) and [investigation tests](../../tests/backend/test_investigation.py)
- [Base synthetic dataset manifest](../../data/dataset_manifest.json)
- [Expanded synthetic benchmark configuration](../../data/benchmarks/expanded_v1/configs/generation_config.json)
- [Approved architecture decisions](../architecture/technology-decisions.md) and [system architecture](../architecture/system-architecture.md)

---

**Audit ends here. No Phase 06B implementation is authorized by this report. Wait for explicit owner approval before proceeding.**
