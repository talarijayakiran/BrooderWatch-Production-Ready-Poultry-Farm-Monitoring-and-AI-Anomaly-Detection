# BrooderWatch System Architecture

**Status:** Architecture baseline for implementation planning. This file describes approved constraints and a proposed structure; it does not assert that any component has been implemented.

## 1. Purpose and scope

BrooderWatch is intended to collect and examine poultry-farm observations, identify unusual patterns, assess operational risk, and present evidence-based findings. The system is a **modular monolith**, not a collection of independently deployed services. Its backend, web application, and operational infrastructure are separate deployable concerns; backend business capabilities remain modules within one application.

The architecture must favor explainability, controlled data handling, and an incremental implementation path. Initial persistence is controlled file-based storage. This baseline does not define a data schema, CSV header, API endpoint, risk formula, mortality denominator, or retention policy.

## 2. Decision status

### Approved constraints

- Python 3.12.9 with FastAPI for the backend.
- React, Vite, and TypeScript for the frontend.
- Pandas and NumPy for data processing.
- Scikit-learn Isolation Forest for anomaly detection.
- Deterministic business rules for risk assessment.
- Restricted Gemini integration for investigations grounded in available evidence.
- JWT authentication and Argon2 password hashing.
- Controlled file-based storage initially.
- Docker Compose, Nginx, and AWS EC2 as the deployment target.
- EBS and private S3 for cloud storage; CloudWatch for monitoring.
- No PostgreSQL, Redis, RDS, EKS, ECS, Kubernetes, NAT Gateway, microservices, multi-agent runtime orchestration, disease diagnosis, medication recommendations, or equipment control.
- The project is in Phase 00. No application behavior is claimed as implemented by these documents.

### Proposed architecture

The module boundaries, data flow, and operational responsibilities below are a proposal to guide implementation. They are not a claim that the modules or interfaces already exist. Refine them only through an explicitly authorized task, without violating approved constraints.

### Unresolved

- The layer-observation contract omits `opening_birds`, which is needed for mortality-rate calculations. Its definition, source, denominator, formula, and reconciliation policy remain unresolved. A proposal is documented in [data-contract.md](data-contract.md); do not derive or persist a mortality rate until the owner approves the required decisions.
- Detailed CSV columns, validation rules, API routes, authorization policy, risk thresholds, file layout, backup/retention policy, and operational service levels have not yet been approved.

## 3. Proposed logical view

```mermaid
flowchart LR
    Operator[Farm operator]
    Browser[React + Vite + TypeScript web application]
    Proxy[Nginx reverse proxy]
    API[FastAPI modular monolith]
    Auth[Authentication module<br/>JWT + Argon2]
    Ingest[Ingestion and validation module]
    Analytics[Data processing module<br/>Pandas + NumPy]
    Detection[Anomaly detection module<br/>Isolation Forest]
    Risk[Deterministic risk assessment module]
    Investigator[Restricted evidence investigator<br/>Gemini integration]
    Storage[Controlled file-based storage]

    Operator --> Browser
    Browser --> Proxy
    Proxy --> API
    API --> Auth
    API --> Ingest
    Ingest --> Analytics
    Analytics --> Detection
    Analytics --> Risk
    Detection --> Risk
    Risk --> Investigator
    Ingest --> Storage
    Analytics --> Storage
    Detection --> Storage
    Risk --> Storage
    Storage --> Investigator
    Investigator --> API
    API --> Browser
```

The diagram is a target logical flow, not a finalized contract. It intentionally shows the investigator receiving existing evidence rather than controlling equipment or making diagnoses. Its exact data inputs, Gemini safeguards, and response format require implementation design and verification.

## 4. Proposed module responsibilities

| Module / concern | Proposed responsibility | Boundary |
|---|---|---|
| Web application | Present available observations and findings; collect user input through approved interfaces. | No direct access to storage files, model internals, or Gemini credentials. |
| API composition | Compose backend modules, apply request-level controls, and expose approved interfaces. | One FastAPI application; do not split into network microservices. Endpoint definitions remain out of scope until the API contract is authorized. |
| Authentication | Verify credentials, hash passwords with Argon2, and issue/validate JWTs. | Token claims, expiry, key management, and roles remain decisions for the relevant implementation task. |
| Ingestion and validation | Accept approved input formats and report validation outcomes. | Exact CSV contract and error semantics are unresolved; do not infer columns. |
| Processing and analytics | Use Pandas and NumPy to prepare data and calculate approved analytical outputs. | Do not embed unapproved business thresholds or mortality calculations. |
| Anomaly detection | Apply Scikit-learn Isolation Forest to approved features and retain evidence needed to explain results. | Model configuration, training/inference lifecycle, and evaluation criteria require a later approved design. |
| Risk assessment | Apply deterministic, versioned business rules to available, validated evidence. | Rules and thresholds must be explicit and testable; ML output does not silently replace the rules. |
| Evidence investigator | Use restricted Gemini assistance to summarize or investigate supplied evidence. | No unsupported assertions, diagnosis, medication advice, or equipment control. Document grounding, data minimization, failure handling, and output review before enabling it. |
| File storage | Store initial application data in controlled files with deliberate access and integrity controls. | File formats, path layout, concurrency, atomicity, backup, retention, and recovery are not defined by this architecture baseline. |

## 5. Proposed deployment view

```mermaid
flowchart TB
    User[Authorized user browser]
    Internet[HTTPS entry point]
    subgraph EC2[AWS EC2 instance]
        Nginx[Nginx]
        Compose[Docker Compose deployment]
        Web[Web application container<br/>React static assets]
        App[Backend container<br/>FastAPI modular monolith]
        Volume[EBS-backed controlled application files]
        Nginx --> Web
        Nginx --> App
        App --> Volume
        Compose -. manages .-> Nginx
        Compose -. manages .-> Web
        Compose -. manages .-> App
    end
    S3[Private S3 bucket]
    CW[CloudWatch]
    User --> Internet --> Nginx
    Volume -. approved backup / object workflows<br/>to be designed .-> S3
    EC2 -. logs and metrics<br/>to be configured .-> CW
```

The EC2, Compose, Nginx, EBS, S3, and CloudWatch elements describe the approved target, not a deployed system. Network exposure, TLS termination, IAM permissions, secret delivery, S3 object policy, backup/restore procedures, CloudWatch signals, and costs must be addressed in the deployment phase. Docker storage currently remains on `C:`; this task makes no filesystem or Docker configuration changes.

## 6. Cross-cutting principles

1. **Evidence before inference:** analytics and AI must operate on validated, available data and preserve traceability to the evidence used.
2. **Deterministic risk rules:** risk decisions must be reproducible from documented rules and inputs.
3. **Bounded AI:** Gemini may investigate supplied evidence only; it is not an authoritative source of new farm facts.
4. **Least privilege and privacy:** protect credentials, tokens, farm data, storage, and external AI requests. Define concrete controls before deployment.
5. **Explicit failure:** malformed input, missing evidence, unavailable storage, or an unavailable AI provider must not become success-shaped output.
6. **Modular monolith:** keep domain responsibilities cohesive and interfaces explicit while deploying the backend as one application.
7. **No silent contract invention:** unresolved schema and business semantics are blockers for dependent implementation, not invitations to guess.

## 7. Architecture change control

Any change to a locked decision requires explicit user approval and an update to the decision log before dependent implementation. A proposed design may be refined within the approved constraints. An unresolved requirement must remain visibly unresolved until a decision is recorded.
