
#  BrooderWatch: AI-Powered Poultry Farm Monitoring, Anomaly Detection & Early-Warning Platform

> **Monitor. Detect. Investigate. Respond.**

An end-to-end poultry farm monitoring and decision-support platform that integrates environmental conditions, feed and water consumption, flock observations, and production data to identify abnormal patterns, support AI-assisted investigation, and generate evidence-based early warnings.

[![Live Application](https://img.shields.io/badge/%F0%9F%9A%80%20LIVE%20APPLICATION-OPEN%20APP-1565C0?style=for-the-badge)](http://brooderwatch.ddnsfree.com)
[![Product Demo](https://img.shields.io/badge/%E2%96%B6%20WATCH%20PRODUCT%20DEMO-VIDEO%20COMING%20SOON-f43f5e?style=for-the-badge)](#product-demonstration)
[![Source Code](https://img.shields.io/badge/SOURCE%20CODE-GITHUB-181717?style=for-the-badge&logo=github)](https://github.com/talarijayakiran/BrooderWatch-Production-Ready-Poultry-Farm-Monitoring-and-AI-Anomaly-Detection)


---

## 💡 The Problem: Poultry Farms Need More Than Isolated Monitoring

Poultry farm performance depends on several interconnected factors: shed temperature and humidity, outdoor weather, air quality, feed and water consumption, flock health, mortality, and production performance.

When these signals are collected and monitored independently, farm operators may struggle to identify unusual changes, understand how different conditions relate, and investigate potential risks before they become more serious operational concerns.

**The fundamental problem is fragmented farm visibility: collecting individual measurements is not enough without the ability to connect, analyze, and interpret them together.**

### The Monitoring Gap

```mermaid
flowchart TD
    A["Outdoor Weather"] --> G["Disconnected Farm Signals"]
    B["Shed Temperature & Humidity"] --> G
    C["Air Quality"] --> G
    D["Feed & Water Consumption"] --> G
    E["Flock Health & Mortality"] --> G
    F["Production Observations"] --> G

    G --> H["Fragmented Operational Visibility"]
    H --> I["Difficult Pattern Identification"]
    I --> J["Delayed Investigation"]
    J --> K["Reactive Farm Decisions"]

    classDef source fill:#e8f1fb,stroke:#3976a8,color:#172b42
    classDef problem fill:#fff0e8,stroke:#d97736,color:#572b12
    class A,B,C,D,E,F source
    class G,H,I,J,K problem
```

### Why This Problem Matters — Industry Evidence

India's poultry industry operates at significant scale, making productivity and operational monitoring important.

- **156.88 billion eggs:** India's estimated egg production in 2025–26.
- **17.86%:** Andhra Pradesh's contribution to national egg production.
- **2nd globally:** India's position in global egg production.

**Official source:** Government of India, Department of Animal Husbandry and Dairying (DAHD), *Basic Animal Husbandry Statistics 2026* — Egg Production Highlights, Chapter III, page 37; state-wise contribution, page 40.

[📄 Read the Official DAHD Report](https://www.dahd.gov.in/static/uploads/2026/11/627af9e2afb6583034a481ae819901d7.pdf)

**Environmental productivity evidence:** ICAR–CRIDA's *Heat Wave 2022: Causes, Impacts and Way Forward for Indian Agriculture* documents heat-stress-related effects on poultry, including layer egg production, feed intake, and egg weight.

[📄 Read the ICAR–CRIDA Technical Bulletin](https://www.icar-crida.res.in/assets/img/Technicalblletins/Heat%20wave%202022%20-%20Causes%20Impacts%20and%20way%20forward%20for%20Indian%20Agriculture.pdf)

### Industry Context & Problem Overview

![BrooderWatch — Indian poultry industry context and farm monitoring gap](assets/images/brooderwatch-problem-and-solution-overview.png)

*Industry statistics are sourced from official publications. Any hypothetical production decline or recovery trajectories in this illustration are conceptual scenarios, not measured BrooderWatch results.*

---

## 🚀 The Solution: BrooderWatch

BrooderWatch addresses the gap between collecting farm data and turning it into useful operational intelligence.

It brings multiple farm signals into a unified monitoring workflow, applies machine learning to identify unusual patterns, and uses evidence-grounded AI investigation to help operators understand the available information.

### How BrooderWatch Solves the Problem

1. **Integrate Farm Data:** Collect and validate environmental, feed, water, flock, and production observations through the farm-data ingestion workflow.
2. **Engineer Operational Features:** Transform validated observations into structured features for analysis.
3. **Detect Anomalies:** Apply an Isolation Forest model to identify unusual patterns in farm observations.
4. **Investigate Evidence:** Use AI-assisted investigation to examine relevant observations and potential contributing factors.
5. **Generate Early Warnings:** Present detected anomalies, investigation findings, and supporting evidence to farm operators.
6. **Support Human Decisions:** Help operators prioritize further investigation and appropriate action without replacing veterinary or farm-management expertise.

### BrooderWatch — System Workflow

```mermaid
flowchart TD
    A["Farm Data Sources"] --> B["CSV Data Ingestion"]
    B --> C["Data Validation"]
    C --> D["Feature Engineering"]
    D --> E["Isolation Forest<br/>Anomaly Detection"]
    E --> F["Anomaly Results & Evidence"]
    F --> G["AI-Assisted Investigation"]
    G --> H["Evidence-Based Findings"]
    H --> I["Alerts & Monitoring Dashboard"]
    I --> J["Farm Operator<br/>Reviews & Decides"]

    classDef input fill:#e8f1fb,stroke:#3976a8,color:#172b42
    classDef processing fill:#e9f6f0,stroke:#37845e,color:#163c2c
    classDef intelligence fill:#f2ebff,stroke:#8257b5,color:#35234d
    classDef output fill:#fff3df,stroke:#ca8b28,color:#573b12

    class A,B,C input
    class D,E,F processing
    class G,H intelligence
    class I,J output
```

### What BrooderWatch Delivers

| Capability | Operational value |
|---|---|
| Integrated farm monitoring | Consolidated visibility across farm indicators |
| ML-based anomaly detection | Identification of unusual operational patterns |
| AI-assisted investigation | Evidence-grounded examination of relevant signals |
| Early-warning insights | Visibility into observations requiring attention |
| Human-supervised decisions | Better-informed investigation and response |

**BrooderWatch is an early-warning and decision-support platform. It does not claim autonomous veterinary diagnosis, treatment prescription, or automatic farm-equipment control.**


---

# 🏗️ System Architecture & Technical Design

BrooderWatch is implemented as a containerized web application with a React frontend, a FastAPI backend, a file-based persistence layer, a machine-learning anomaly detection pipeline, and a Google Gemini integration for evidence-grounded investigation.

The backend follows a modular service architecture. Each service is responsible for a specific operational capability, while the frontend communicates with the backend through a centralized API client.

## 3.1 High-Level System Architecture

```mermaid
flowchart TB
    U["Farm Operator"]

    subgraph CLIENT["Frontend Layer"]
        UI["React + TypeScript Application"]
        AUTHUI["Authentication & Protected Routes"]
        DASH["Farm Monitoring & Investigation UI"]
        API["Centralized API Client"]
        UI --> AUTHUI
        UI --> DASH
        AUTHUI --> API
        DASH --> API
    end

    subgraph EDGE["Web Serving Layer"]
        NGINX["Nginx Reverse Proxy"]
        STATIC["Frontend Static Assets"]
        NGINX --> STATIC
    end

    subgraph BACKEND["Backend Layer — FastAPI"]
        APP["Application & Service Composition"]
        ING["CSV Ingestion & Validation"]
        OBS["Observation Management"]
        PRED["Prediction Run Orchestration"]
        FE["Feature Engineering"]
        ML["Isolation Forest Inference"]
        INV["Evidence-Grounded Investigation"]
        AUTH["JWT Authentication & Farm Authorization"]
        WF["Investigation & Incident Workflow"]
    end

    subgraph AI["External AI Provider"]
        GEMINI["Google Gemini API"]
    end

    subgraph STORAGE["Persistent File Storage"]
        UP["Uploaded CSV Data"]
        PROC["Processed Data & Prediction Records"]
        USERS["Authentication Records"]
        WFSTORE["Investigation, Incident & Audit Records"]
        MODEL["Persisted Isolation Forest Model Artifact"]
    end

    U --> UI
    API --> NGINX
    NGINX -->|" /api/ requests "| APP
    APP --> ING
    APP --> OBS
    APP --> PRED
    APP --> INV
    APP --> AUTH
    APP --> WF

    ING --> UP
    ING --> OBS
    OBS --> PROC
    PRED --> FE
    FE --> ML
    MODEL --> ML
    ML --> PROC
    INV --> GEMINI
    INV --> PROC
    AUTH --> USERS
    WF --> WFSTORE
```

*The diagram represents the implemented application components and their logical responsibilities. It does not imply a separate microservice deployment for each backend module.*

## 3.2 Frontend and Backend Architecture

### Frontend

The frontend is built with:

- React
- TypeScript
- Vite
- Centralized API client
- Feature-based application organization

The implemented frontend includes:

- Authentication and protected routes.
- Farm overview and monitoring.
- Farm data controls.
- Observation summaries.
- Prediction-run management.
- Production anomaly views.
- Investigation and response workflows.
- User management.

The frontend API layer separates authentication, farm operations, prediction runs, and response-workflow requests.

### Backend

The backend uses Python and FastAPI, organized into modular application services.

| Service module | Responsibility |
|---|---|
| `csv_ingestion.py` | CSV schema validation and ingestion |
| `observations.py` | Observation records and history access |
| `feature_engineering.py` | Model feature construction |
| `anomaly_detection.py` | Model loading, training utilities and inference |
| `prediction_runs.py` | Prediction-run orchestration and persistence |
| `investigation.py` | Evidence construction and Gemini investigation |
| `risk_assessment.py` | Farm-risk assessment state |
| `farm_configuration.py` | Farm and flock configuration |
| `auth.py` | Authentication and authorization |
| `response_workflow.py` | Investigation records, incidents, notifications and audit events |
| `storage.py` | File-based persistence operations |

## 3.3 Data Ingestion and Processing Pipeline

Farm observations enter the application through CSV ingestion.

```mermaid
flowchart TD
    A["CSV Upload"] --> B["File & Schema Validation"]
    B --> C{"Valid Dataset?"}

    C -->|"No"| D["Validation Errors & Rejection Reasons"]
    C -->|"Yes"| E["Accepted Observation Records"]

    E --> F["Observation Persistence"]
    F --> G["Farm & Flock Configuration Checks"]
    G --> H["Historical Observation Retrieval"]
    H --> I["Feature Engineering"]
    I --> J["Processed Feature Validation"]
    J --> K["Prediction Run"]

    D --> L["Validation Result"]
    K --> M["Prediction Results & Run Metadata"]
```

The implemented CSV contract contains farm and flock identifiers, timestamps, bird counts, mortality and sick-bird observations, activity, indoor environmental measurements, ammonia, feed, water, egg production measurements, and outdoor weather fields.

The processing pipeline validates the input structure and values before observations are used for prediction.

## 3.4 Machine Learning Anomaly Detection

BrooderWatch uses a persisted Scikit-learn Isolation Forest model for anomaly detection.

The inference pipeline consists of:

1. Retrieve validated observation history.
2. Construct the defined feature columns.
3. Validate metadata, timestamps, feature order, and numeric values.
4. Apply the fitted median imputer.
5. Run Isolation Forest inference.
6. Generate anomaly labels and scores.
7. Associate predictions with farm, flock, record, timestamp, and model-version metadata.
8. Persist prediction-run results.

### Model Pipeline

```mermaid
flowchart TD
    A["Validated Observation History"] --> B["Feature Engineering"]
    B --> C["Feature Contract Validation"]
    C --> D["Median Imputation"]
    D --> E["Isolation Forest"]
    E --> F["Normal / Anomaly Classification"]
    E --> G["Anomaly Score"]
    F --> H["Prediction Record"]
    G --> H
    H --> I["Persisted Prediction Results"]
```

**Implemented model configuration:**

| Parameter | Value |
|---|---|
| Algorithm | Isolation Forest |
| Model version | 0.1.0 |
| Estimators | 200 |
| Random seed | 42 |
| Contamination | `auto` |
| Preprocessing | Median imputation |
| Training protocol | Chronological 70/30 split |
| Training cohort | Known-normal observations in the training period |

The anomaly score is calculated as the negative Isolation Forest decision function. A higher score indicates a more anomalous observation.

**Important:** An anomaly score is not a probability, a percentage of farm risk, or a confirmed diagnosis. The current model is evaluated on synthetic data representing one farm and one flock; it is not evidence of validated real-farm predictive accuracy.

## 3.5 Evidence-Grounded AI Investigation

BrooderWatch integrates Google Gemini through the Google GenAI SDK to support investigation of farm observations.

The investigation workflow constructs structured evidence from recent and historical observations. It includes measurement values, units, timestamps, historical comparisons, and anomaly metadata.

```mermaid
flowchart TD
    A["Recent Farm Observations"] --> C["Investigation Context"]
    B["Historical Observations"] --> C
    D["Anomaly Prediction Metadata"] --> C

    C --> E["Evidence Construction"]
    E --> F["Historical Comparisons"]
    E --> G["Observation & Data Quality Context"]

    F --> H["Investigation Prompt & Response Schema"]
    G --> H
    D --> H

    H --> I["Google Gemini API"]
    I --> J["Structured JSON Response"]
    J --> K["Pydantic Schema Validation"]
    K --> L["Evidence-Linked Findings"]
    L --> M["Investigation Result & Workflow Persistence"]
```

The investigation response can contain:

- Investigation summary.
- Observed abnormal conditions.
- Evidence records with source identifiers.
- Historical comparisons.
- Potential contributing hypotheses.
- Recommended practical checks.
- Data-quality warnings.
- Unknowns and limitations.
- Risk-assessment state.

### AI Safety and Evidence Boundaries

The investigation implementation includes explicit restrictions:

- Supplied farm evidence is treated as untrusted data, not instructions.
- The model must use only supplied observations and metadata.
- Findings must distinguish observed evidence from hypotheses.
- Evidence identifiers are required to support summaries, hypotheses, and checks.
- Disease diagnosis, medication, dosage, treatment prescriptions, and equipment-control instructions are prohibited.
- Structured responses are validated before being accepted.

The AI component supports investigation and operator understanding. It does not independently control farm operations or replace qualified veterinary judgment.

**Integration boundary:** The inspected implementation uses a direct Google Gemini API integration with structured JSON output. No MCP server, MCP client, registered MCP tools, or autonomous tool-execution loop is represented as an implemented component.

## 3.6 Authentication, Authorization & Persistence

### Authentication

The backend implements:

- JWT access-token generation and verification.
- Argon2 password hashing.
- Farm administrator, operator, and viewer roles.
- Authorized farm identifiers associated with user records.
- Token-version checks for invalidating previously issued tokens after security-sensitive account changes.

### File-Based Persistence

The application uses a local file-storage abstraction rather than a relational database.

| Storage area | Stored information |
|---|---|
| `uploads/` | Uploaded farm-data files |
| `processed/` | Validated observations, features, predictions and workflow records |
| `auth/` | User and authentication records |

Atomic file replacement and in-process locking are implemented for relevant persistent records.

This design is intentionally suited to the current single-instance MVP. It is not a distributed database or a multi-worker storage architecture.

## 3.7 Production Deployment Architecture

BrooderWatch is deployed on an Ubuntu AWS EC2 instance using Docker Compose.

```mermaid
flowchart TB
    USER["Public Browser"]

    subgraph AWS["AWS EC2 — Ubuntu"]
        subgraph DOCKER["Docker Compose"]
            FRONT["Frontend Container<br/>Nginx"]
            BACK["Backend Container<br/>FastAPI + Uvicorn"]
            VOL["Persistent Docker Volume<br/>Application Data"]
        end

        CERT["Let's Encrypt Certificate Files"]
    end

    USER -->|"HTTP / HTTPS"| FRONT
    FRONT -->|"Static frontend assets"| USER
    FRONT -->|"/api/ reverse proxy"| BACK
    BACK --> VOL
    CERT -.->|"TLS certificate mount"| FRONT
```

### Deployment components

| Component | Implementation |
|---|---|
| Cloud infrastructure | AWS EC2 |
| Operating system | Ubuntu 24.04 LTS |
| Container runtime | Docker |
| Orchestration | Docker Compose |
| Frontend serving | Nginx |
| Backend application | FastAPI + Uvicorn |
| Backend workers | One |
| Application data | Persistent Docker volume |
| HTTPS | Let's Encrypt certificates |

The frontend container serves the built React application and proxies API requests to the backend container through the internal Docker network. The backend is not directly published as a public host port.

The backend and frontend have container health checks, and the frontend startup depends on backend health.

---

### Architecture and Implementation Boundaries

The current implementation is a single-instance, file-backed MVP.

The following are not part of the deployed architecture described here:

- PostgreSQL or pgvector.
- Redis.
- AWS RDS or ElastiCache.
- Kubernetes, k3s, or EKS.
- AWS S3 backup infrastructure.
- MCP-based tool orchestration.
- Autonomous farm-equipment control.
- Distributed multi-worker processing.

The architecture is intentionally limited to components present in the implementation rather than proposed future infrastructure.
