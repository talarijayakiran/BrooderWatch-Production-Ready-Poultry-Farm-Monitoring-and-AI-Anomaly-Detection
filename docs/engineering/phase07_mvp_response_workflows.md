# Phase 07 MVP response workflows

## Current observation data

The selected local synthetic source (`synthetic-base`) contains 215 observations from `2025-05-01T09:00:00+00:00` through `2025-12-01T09:00:00+00:00`. Every stored event timestamp in that source uses an explicit UTC offset of `+00:00`. Farm Monitoring applies optional inclusive calendar-date filters against the date component of each stored timestamp, preserves source/farm/flock selection, and shows an empty state when no rows match. An inverted date interval is rejected by the API. The synthetic source is labeled in the UI and cannot be submitted to the uploaded-ingestion prediction workflow.

There are currently no accepted CSV ingestion batches in the configured local storage. Prediction processing therefore requires an operator to upload a valid CSV batch and provision verified farm/flock configuration first.

## Production and anomaly review

Production & Anomalies uses the existing farm/flock/source selectors and the Phase 07B prediction-run API. It shows ingestion sources eligible for processing, prior runs for the selected farm/flock, run status, target/prediction counts, model version, completion time, record IDs, event timestamps, labels, and scores. Farm Admin and Farm Operator roles can start or retry; Farm Viewer can view results within farm authorization. Incomplete or failed runs do not render prediction rows. Scores are model outputs and are not probabilities, diagnoses, or farm-risk percentages.

The page reuses the current Isolation Forest and prediction artifacts; it does not train a model. Synthetic base observations are visibly labeled and are not eligible targets.

## Persistent investigation and response records

The existing constrained Gemini investigation service is called only for a completed, farm-authorized prediction run. The API derives farm/flock configuration from the persisted run snapshot and builds evidence from the target ingestion and its accepted same-flock history source IDs. It does not include unrelated farms or the synthetic base source. The existing evidence validation, prompt restrictions, response schema, and safe provider-error mapping remain in force. An investigation is a decision-support report: model-generated explanations are hypotheses, not verified observations, disease diagnoses, treatment instructions, or equipment controls.

Investigation metadata, selected target/evidence record IDs, history source IDs, response, state, and timestamps are persisted in one structured file:

```text
processed/
  response_workflow.json
```

The file is replaced atomically through `LocalFileStorage.atomic_write_bytes()`. The store uses a process-local lock and is intended for the existing single-process file-storage deployment. There is no database, multi-process lock, or distributed transaction. A startup recovery pass changes persisted `pending` and `running` investigations to `failed` with a safe interruption message. Failed reports contain no response body.

Incidents can be opened by an operator/admin from a finding in a completed investigation. The user explicitly chooses the finding; the server derives linked farm, flock, run, investigation, and evidence IDs. Severity is always `unclassified`; no automatic thresholds are introduced. The supported incident lifecycle is `open` to `acknowledged` or `resolved`, then `acknowledged` to `resolved`.

Investigation outcomes and new incidents create in-app notifications for active users authorized for that farm. A user can list and mark only their own notifications as read. The store records prediction-run creation, investigation lifecycle, incident creation/status updates, and notification-read actions as farm-scoped audit entries. Email, SMS, push, and external notification delivery are not implemented.

## API routes

All routes use bearer authentication and the configured `/api/v1` prefix.

| Method and route | Capability | Authorization |
|---|---|---|
| `GET /prediction-runs?farm_id=…&flock_id=…` | List a farm/flock's runs | Authenticated, farm-scoped |
| `POST /prediction-runs/{run_id}/investigations` | Start and persist an investigation | Farm Admin or Farm Operator; authorized farm |
| `GET /investigations?farm_id=…&flock_id=…` | List investigations | Authenticated, farm-scoped |
| `GET /investigations/{investigation_id}` | Read an investigation | Authenticated; cross-farm resource concealed as 404 |
| `POST /incidents` | Open incident from an investigation finding | Farm Admin or Farm Operator |
| `GET /incidents?farm_id=…` | List farm incidents | Authenticated, farm-scoped |
| `GET /incidents/{incident_id}` | Read an incident | Authenticated; cross-farm resource concealed as 404 |
| `PATCH /incidents/{incident_id}` | Acknowledge or resolve | Farm Admin or Farm Operator; authorized farm |
| `GET /notifications` | List current user's authorized notifications | Authenticated, user/farm scoped |
| `PATCH /notifications/{notification_id}/read` | Mark own notification as read | Authenticated, user/farm scoped |
| `GET /farms/{farm_id}/audit` | Read farm audit history | Authenticated, farm-scoped |

The legacy `POST /investigations` request API remains available and unchanged; persisted run-based investigations use the nested prediction-run route.

## Frontend behavior

The existing navigation's Production & Anomalies and AI Investigation & Response routes now render backend-backed pages. The latter includes investigation report selection, finding evidence references, incident list/status actions, farm audit history, and permission-aware writes. The header notification control loads the authenticated user's in-app notifications and marks a selected notification read before navigating to the response workspace. The frontend uses the existing in-memory bearer-token client and does not persist access tokens in web storage.

The repository's frontend tests use Node's built-in test runner. API request construction and state helpers are tested there. No installed React component-testing framework is present; no dependency was added, so browser/component interaction testing remains a limitation.

## Verification and local operation

Backend tests use temporary storage fixtures for prediction and response-workflow persistence. Frontend checks use the installed frontend dependencies:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\backend -v
Set-Location frontend
npm run build
npm run lint
node --experimental-strip-types --test tests/*.test.ts
```

The local synthetic dataset alone cannot exercise the accepted-ingestion prediction or investigation workflow. A live end-to-end run also requires a valid authenticated operator session, an accepted uploaded batch, verified configuration, and the existing Gemini key. Do not alter the synthetic dataset or configuration to create a demo workflow.
