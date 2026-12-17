# BrooderWatch Coding Standards

**Status:** Engineering baseline for forthcoming implementation. These standards do not imply application code exists.

## General

- Make small, cohesive changes that address the authorized requirement; avoid unrelated refactoring.
- Follow established repository conventions. Where none exist, use clear names, explicit boundaries, and consistent formatting.
- Prefer readable, typed interfaces and explicit validation over implicit coercion or untyped data flow.
- Keep approved decisions, implementation status, and unresolved questions distinct.
- Do not add dependencies or services without authorization and a documented need.

## Backend — Python 3.12.9 and FastAPI

- Use Python 3.12.9-compatible syntax and typing.
- Keep API transport concerns separate from domain rules, storage operations, and external-provider integration within the modular monolith.
- Validate untrusted input at boundaries. Use the approved data contract; do not invent field names, units, defaults, or coercion behavior.
- Return explicit errors for invalid input and unavailable dependencies. Do not broadly catch exceptions, silently default, or return success-shaped fallbacks.
- Keep deterministic risk rules independent from Isolation Forest behavior and test each separately.
- Store and expose only information needed by the authorized workflow; protect credentials and sensitive data.
- Use Argon2 for password hashing and JWT according to an explicitly approved token/key policy. Never store plaintext passwords or commit secrets.

## Frontend — React, Vite, TypeScript

- Keep UI components focused and type API boundaries; do not duplicate authoritative business rules in the client.
- Represent loading, empty, success, validation, and failure states explicitly where applicable.
- Avoid implying that AI output is a verified fact. Present its evidence and limitations according to the approved UX and contract.
- Do not embed secrets, provider credentials, or privileged storage access in client assets.

## Data processing and machine learning

- Use Pandas and NumPy for approved processing; preserve input provenance and distinguish missing from zero.
- Define feature meaning, units, missing-value handling, and transformations before relying on them.
- Use the approved Scikit-learn Isolation Forest approach only for anomaly detection. Record the model configuration and evaluation evidence when implementation is authorized.
- Make calculations reproducible and testable with fixtures. Do not invent mortality calculations or use an unapproved denominator.

## Risk and AI boundaries

- Risk assessment uses deterministic, documented business rules; rules and thresholds must be testable and versioned.
- Gemini integration is restricted to available evidence. Minimize submitted data, handle provider errors explicitly, and validate output before display.
- No disease diagnosis, medication recommendation, equipment control, unsupported factual assertion, or multi-agent runtime orchestration.
- AI output must not silently override deterministic risk rules or be represented as a diagnosis.

## Storage, security, and operations

- Initial storage is controlled file-based storage. Define access control, atomicity, concurrency, backups, retention, and recovery before relying on them operationally.
- Do not introduce PostgreSQL, Redis, RDS, EKS, ECS, Kubernetes, or NAT Gateway.
- Treat user input, uploaded files, model artifacts, tokens, logs, and external provider payloads as security-sensitive where appropriate.
- Use least privilege; do not log credentials, tokens, or unnecessarily sensitive content.
- Deployment targets remain Docker Compose, Nginx, AWS EC2, EBS, private S3, and CloudWatch.

## Testing and review

- Add or update tests for behavior changed; include negative and failure-path tests for boundary behavior.
- Test deterministic rules and calculations with known inputs and expected outputs.
- Report the exact validation command and observed outcome. Tests not run must be labeled not run.
- Review the final diff for scope, accidental secrets, unrelated edits, and claims unsupported by implementation evidence.
