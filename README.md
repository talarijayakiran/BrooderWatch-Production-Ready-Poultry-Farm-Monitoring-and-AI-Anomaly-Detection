
#  BrooderWatch: AI-Powered Poultry Farm Monitoring, Anomaly Detection & Early-Warning Platform

> **Monitor. Detect. Investigate. Respond.**

An end-to-end poultry farm monitoring and decision-support platform that integrates environmental conditions, feed and water consumption, flock observations, and production data to identify abnormal patterns, support AI-assisted investigation, and generate evidence-based early warnings.

[![Live Application](https://img.shields.io/badge/%F0%9F%9A%80%20LIVE%20APPLICATION-OPEN%20APP-1565C0?style=for-the-badge)](http://brooderwatch.ddnsfree.com)
[![Product Demo](https://img.shields.io/badge/%E2%96%B6%20WATCH%20PRODUCT%20DEMO-VIDEO%20COMING%20SOON-f43f5e?style=for-the-badge)](https://drive.google.com/file/d/1TCPWqOKWON_bMUMMUBekD1ladg3rQjdU)
[![Source Code](https://img.shields.io/badge/SOURCE%20CODE-GITHUB-181717?style=for-the-badge&logo=github)](https://github.com/talarijayakiran/BrooderWatch-Production-Ready-Poultry-Farm-Monitoring-and-AI-Anomaly-Detection)


## Live Application
[Open BrooderWatch Live App](http://brooderwatch.ddnsfree.com)

> **Demo Login Credentials**
> - **Email / Username:** `owner@example.com`
> - **Password:** `Brooder@Watch#2026!X8`
> - **Role:** Viewer / Demo User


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

![BrooderWatch — Indian poultry industry context and farm monitoring gap](assets/images/brooderwatch-problem-and-solution-ooverview.jpeg)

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

The next section is **Section 04 — Core Features & Application Capabilities**.

This section should explain what an evaluator can actually use in the deployed application, not just repeat the backend architecture. We should distinguish implemented functionality from experimental or limited functionality.

## **Section 04 — Core Features & Application Capabilities**

---

# 🚀 Core Features & Application Capabilities

BrooderWatch brings farm-data ingestion, observation monitoring, machine-learning anomaly detection, and evidence-grounded investigation into a single web application.

The application is organized around the farm operator's workflow: access the farm workspace, review available observations, execute prediction runs, inspect unusual patterns, and investigate findings using the available evidence.

## 4.1 Secure Authentication & Role-Based Access

BrooderWatch provides an authenticated application environment with farm-scoped authorization.

Implemented capabilities:

- JWT-based authentication.
- Secure password hashing using Argon2.
- Protected frontend routes.
- Farm-scoped access control.
- Role-based permissions for farm users.
- User management for authorized administrators.

## 4.2 Farm Overview & Monitoring

The farm workspace provides an interface for reviewing available farm information and observation records.

Capabilities include:

- Farm overview.
- Flock context.
- Observation summaries.
- Farm monitoring views.
- Farm-data controls.
- Historical observation access where records are available.

The monitoring interface is intended to help operators review recorded farm conditions rather than assume that every measurement is continuously collected from physical IoT sensors.

## 4.3 CSV-Based Farm Data Ingestion

BrooderWatch supports structured CSV ingestion for farm observations.

Capabilities include:

- CSV upload.
- Input-schema validation.
- Required-field and data-type checks.
- Timestamp and identifier validation.
- Rejection of invalid input.
- Accepted-ingestion tracking.
- Observation persistence for downstream processing.

This allows the MVP to work with structured datasets without requiring physical sensor hardware or an IoT gateway.

## 4.4 Machine Learning Anomaly Detection

The application uses a persisted Isolation Forest model to identify observations that deviate from learned patterns.

Capabilities include:

- Feature engineering from validated observations.
- Historical-data retrieval.
- Model-based prediction runs.
- Normal/anomaly classification.
- Anomaly-score generation.
- Prediction metadata and model-version tracking.
- Persisted prediction-run results.
- Production anomaly views.

Anomaly detection is intended to identify unusual observations for further investigation. It does not independently establish the cause or severity of a farm problem.

## 4.5 AI-Assisted Farm Investigation

BrooderWatch integrates Google Gemini to help interpret supplied farm observations and prediction context.

Capabilities include:

- Recent and historical observation context.
- Evidence construction with measurement values and units.
- Historical comparisons.
- Structured investigation summaries.
- Potential contributing hypotheses.
- Recommended practical checks.
- Evidence references.
- Data-quality warnings and unknowns.
- Investigation limitations.

The investigation output is advisory. It does not provide veterinary diagnosis, prescribe treatment, recommend medication, or control farm equipment.

## 4.6 Investigation & Response Workflow

The application includes a response-workflow capability that connects investigation results with operational follow-up records.

The implemented application includes workflow-related functionality for:

- Investigation records.
- Incident records.
- Notifications.
- Audit events.
- Response-workflow views.

These records support traceability of investigation and follow-up activity. They should not be interpreted as proof that external messaging channels or automated farm-control systems are integrated.

## 4.7 Farm & Flock Configuration

BrooderWatch includes farm and flock configuration capabilities to associate observations and prediction records with the correct operational context.

The data model recognizes both:

- Layer flocks.
- Broiler flocks.

Layer-specific production measurements must not be interpreted as broiler production metrics. The MVP's primary demonstration focuses on a single layer flock.

## 4.8 Application User Interface

The frontend provides dedicated application views for the main operational workflows.

| Application area       | Purpose                                   |
| ---------------------- | ----------------------------------------- |
| Sign-in                | Authenticated application access          |
| Farm overview          | Farm workspace and summary                |
| Farm monitoring        | Observation and monitoring views          |
| Data controls          | Farm-data operations                      |
| Prediction runs        | Execute and review prediction workflows   |
| Production anomalies   | Inspect anomaly results                   |
| Investigation response | Review investigation and response records |
| User management        | Manage authorized application users       |

## 4.9 Current MVP Boundaries

The following distinctions are important when evaluating the application:

| Capability                                        | Current status                                                              |
| ------------------------------------------------- | --------------------------------------------------------------------------- |
| CSV-based data ingestion                          | Implemented                                                                 |
| Observation validation and persistence            | Implemented                                                                 |
| Isolation Forest inference                        | Implemented                                                                 |
| Prediction-run persistence                        | Implemented                                                                 |
| JWT authentication and farm authorization         | Implemented                                                                 |
| Gemini investigation integration                  | Implemented in code; live provider reliability must be evaluated separately |
| Evidence-linked investigation structure           | Implemented in code                                                         |
| Deterministic farm-risk scoring                   | Not currently implemented                                                   |
| Physical IoT sensor ingestion                     | Not implemented                                                             |
| Autonomous equipment control                      | Not implemented                                                             |
| Veterinary diagnosis or treatment recommendations | Not supported                                                               |
| Validated real-farm predictive performance        | Not established                                                             |

BrooderWatch is a software MVP demonstrating an integrated monitoring, anomaly-detection, and investigation workflow. Its current results should be interpreted within the limits of its synthetic-data evaluation and single-farm demonstration scope.

---


## 05. Technology Stack & Engineering Choices

BrooderWatch uses a Python-based backend, a TypeScript-based web frontend, machine learning libraries for anomaly detection, file-backed persistence, and containerized deployment.

The technology stack was selected to support the MVP's primary requirements: structured farm-data ingestion, anomaly detection, evidence-grounded investigation, secure application access, and deployment on a cost-conscious cloud environment.

### 5.1 Technology Stack Overview

| Layer | Technology | Responsibility |
|---|---|---|
| Backend Language | Python 3.13 | Backend application and ML implementation |
| Backend Framework | FastAPI | REST API development and request handling |
| Data Validation | Pydantic / Pydantic Settings | Request validation, configuration management, and structured data models |
| Data Processing | Pandas, NumPy | CSV processing and numerical data operations |
| Machine Learning | Scikit-learn | Isolation Forest anomaly detection |
| Model Persistence | Joblib | Serialization and loading of the trained ML model |
| AI Integration | Google GenAI SDK | Integration with Google's Gemini models for evidence-grounded investigation |
| Frontend Framework | React 19 | Interactive web application |
| Frontend Language | TypeScript 7 | Type-safe frontend development |
| Frontend Build Tool | Vite 8 | Frontend development server and production build |
| Web Server | Nginx | Frontend delivery and reverse proxy for backend API requests |
| Authentication | JWT (HS256) | Token-based authentication |
| Password Security | Argon2 | Password hashing |
| Application Storage | JSON, JSONL, CSV, and model artifacts | File-backed application data and persistence |
| Containerization | Docker | Backend and frontend container images |
| Container Orchestration | Docker Compose | Multi-container application deployment |
| Cloud Infrastructure | AWS EC2 | Hosting the deployed application |
| Operating System | Ubuntu 24.04 LTS | Cloud server operating environment |

### 5.2 Backend Engineering

**Python 3.13 and FastAPI**

Python is used for the backend because the application combines API development, data processing, machine learning, and AI integration.

FastAPI provides the application API layer, while Pydantic models support structured validation of incoming requests and application data.

The backend follows a modular-monolith approach: application responsibilities are separated into modules within one deployable backend application rather than distributed across independently deployed microservices.

**Data Processing and Machine Learning**

Pandas and NumPy handle tabular and numerical data operations. Scikit-learn provides the Isolation Forest implementation used for experimental anomaly detection.

Joblib persists the trained model artifact so the application can load the model for prediction without retraining it during every request.

### 5.3 Machine Learning Engineering Choices

**Scikit-learn Isolation Forest**

BrooderWatch uses Isolation Forest as its initial anomaly-detection approach.

The implementation uses:

- 200 estimators.
- Random seed: `42`.
- Automatic contamination setting.
- Median-based missing-value imputation.
- Chronological 70/30 training and evaluation split.
- Known-normal observations from the training period for model fitting.

The model produces an anomaly score derived from its decision function.

**Important interpretation boundary:** The anomaly score indicates how unusual an observation is relative to the learned data distribution. It is not a probability of a poultry health problem, a veterinary diagnosis, or a farm-risk percentage.

The current model was developed and evaluated using synthetic data. Its results must not be interpreted as proof of predictive accuracy on real poultry farms.

### 5.4 AI Integration

**Google GenAI SDK and Gemini**

The backend integrates Google's GenAI SDK to support AI-assisted investigation of farm observations and anomaly evidence.

The investigation workflow is designed to:

- Examine supplied farm evidence.
- Produce structured investigation output.
- Identify possible hypotheses without presenting them as confirmed causes.
- Reference supporting evidence.
- Identify missing information and uncertainties.
- Recommend checks for human review.

The integration uses structured JSON output and disables provider-side storage through `store=False`.

AI-generated investigation content is advisory. It does not replace veterinary expertise, establish a confirmed diagnosis, prescribe treatment, or autonomously control farm equipment.

The existence of the integration in the codebase should not be confused with verified provider availability or consistently successful live investigation requests.

### 5.5 Frontend Engineering

**React 19, TypeScript 7, and Vite 8**

The frontend is implemented using React and TypeScript.

React provides the component-based application interface, while TypeScript supports type checking and clearer data contracts between frontend components.

Vite provides the development and production build workflow.

The frontend communicates with the backend through a centralized API client. In the deployed architecture, Nginx routes API requests to the backend, avoiding the need to expose the backend application port publicly.

### 5.6 Application Security

Security controls are implemented at the application and deployment levels.

| Technology / Mechanism | Engineering Responsibility |
|---|---|
| JWT with HS256 | Signed authentication tokens |
| Argon2 | Secure password hashing |
| Pydantic validation | Validation of structured application input |
| Farm-scoped authorization | Restricting access to farm-specific resources |
| SecretStr | Reducing accidental exposure of sensitive configuration values |
| Environment variables | Separating deployment configuration from application source code |
| Restricted file permissions | Protecting sensitive files in supported deployment environments |
| Path validation | Preventing storage operations from escaping their intended directories |

Authentication and authorization are application responsibilities. Nginx provides request routing and frontend delivery; it does not replace backend authorization checks.

### 5.7 Storage Engineering

**File-backed persistence**

The MVP uses local file-backed storage rather than a separate database service.

| Format | Purpose |
|---|---|
| CSV | Tabular farm-data ingestion |
| JSON | Structured configuration and application records |
| JSONL | Append-oriented incident and event records |
| Joblib artifacts | Persisted machine learning model |

The storage implementation includes atomic file replacement and path-traversal protection.

This approach reduces infrastructure requirements and is appropriate for the current single-instance MVP. However, it introduces limitations around concurrent writes, horizontal scaling, multi-instance deployment, and operational recovery.

Consequently, the deployed backend is configured to use a single worker. The current file-backed architecture should not be treated as a horizontally scalable persistence system.

### 5.8 Deployment and Infrastructure

**Docker, Docker Compose, Nginx, and AWS EC2**

The application is packaged into separate backend and frontend container images.

Docker Compose manages the application containers and their configuration. Nginx serves the frontend and reverse-proxies API requests to the internal backend service.

The cloud deployment uses an Ubuntu-based AWS EC2 instance.

The deployment architecture deliberately avoids introducing additional infrastructure services that are unnecessary for the current MVP.

The deployed application therefore uses:

- One EC2 instance.
- Docker containers for the application.
- Docker Compose for container management.
- Nginx for web serving and reverse proxy.
- Local persistent storage on the EC2 root EBS volume.

### 5.9 Engineering Trade-offs

The current technology choices prioritize implementation simplicity, low infrastructure overhead, and a manageable deployment model.

| Engineering Decision | Benefit | Trade-off / Limitation |
|---|---|---|
| FastAPI modular monolith | Straightforward API development and deployment | Backend modules are not independently scalable |
| Isolation Forest | Practical initial unsupervised anomaly-detection approach | Requires appropriate real-world data and evaluation before operational use |
| File-backed storage | Avoids database infrastructure and service costs | Limited concurrency and horizontal scalability |
| Single backend worker | Avoids multi-worker coordination problems with file-backed state | Limits concurrent request processing capacity |
| Gemini integration | Enables structured AI-assisted investigation | Depends on external provider availability and configuration |
| Docker Compose | Simple multi-container deployment | Not a replacement for a large-scale orchestration platform |
| Single EC2 instance | Low operational complexity and infrastructure overhead | Single-instance availability and capacity limitations |

### 5.10 Technologies Deliberately Excluded

The current MVP does not depend on the following technologies:

- PostgreSQL or Redis.
- pgvector or an external vector database.
- Kubernetes, k3s, or Amazon EKS.
- Amazon RDS or ElastiCache.
- Amazon S3 backup pipelines.
- Amazon CloudWatch monitoring configuration.
- Terraform-managed infrastructure.
- Paid LLM APIs or Amazon Bedrock.

These technologies are not presented as implemented components of BrooderWatch. They may be considered in future architectural revisions if actual requirements justify their introduction.

### 5.11 Engineering Philosophy

BrooderWatch follows a simple engineering principle:

**Choose the smallest technology stack that satisfies the actual application requirements without creating unnecessary operational complexity.**

The MVP prioritizes a working end-to-end application, traceable data processing, interpretable anomaly evidence, controlled AI integration, secure access, and practical cloud deployment.

Future infrastructure changes should be driven by measurable requirements such as data volume, concurrent users, availability targets, recovery requirements, and demonstrated scaling limitations—not by technology adoption for its own sake.

## 06. Project Structure & Codebase Organization

BrooderWatch follows a modular project structure that separates backend application logic, frontend functionality, machine learning workflows, datasets, automated tests, documentation, and deployment configuration.

The organization is designed to make the application easier to understand, maintain, test, and extend without introducing unnecessary service boundaries.

### 6.1 Repository Structure

The following is a representative view of the project organization. Generated files, local environment files, caches, and temporary review artifacts are intentionally omitted.

```text
BrooderWatch/
│
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── exceptions.py
│   │   │   └── logging.py
│   │   │
│   │   ├── services/
│   │   │   ├── auth.py
│   │   │   ├── anomaly_detection.py
│   │   │   ├── csv_ingestion.py
│   │   │   ├── farm_configuration.py
│   │   │   ├── feature_engineering.py
│   │   │   ├── investigation.py
│   │   │   ├── observations.py
│   │   │   ├── prediction_runs.py
│   │   │   ├── response_workflow.py
│   │   │   ├── risk_assessment.py
│   │   │   └── storage.py
│   │   │
│   │   └── main.py
│   │
│   ├── scripts/
│   │   ├── generate_dataset.py
│   │   ├── generate_features.py
│   │   └── ...
│   │
│   ├── requirements.txt
│   └── requirements-dev.txt
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   │   └── AppRouter.tsx
│   │   │
│   │   ├── features/
│   │   │   ├── farms/
│   │   │   │   ├── FarmMonitoringPage.tsx
│   │   │   │   ├── InvestigationResponsePage.tsx
│   │   │   │   ├── PredictionRunPanel.tsx
│   │   │   │   ├── ProductionAnomaliesPage.tsx
│   │   │   │   └── ...
│   │   │   │
│   │   │   └── welcome/
│   │   │       └── WelcomePage.tsx
│   │   │
│   │   ├── layout/
│   │   │   ├── AppShell.tsx
│   │   │   ├── NotificationMenu.tsx
│   │   │   └── Topbar.tsx
│   │   │
│   │   ├── lib/
│   │   │   └── api/
│   │   │       ├── client.ts
│   │   │       ├── config.ts
│   │   │       ├── predictionRuns.ts
│   │   │       └── responseWorkflows.ts
│   │   │
│   │   ├── App.css
│   │   └── ...
│   │
│   ├── tests/
│   ├── package.json
│   ├── package-lock.json
│   ├── index.html
│   └── vite.config.ts
│
├── data/
│   ├── raw/
│   ├── processed/
│   ├── labels/
│   ├── configs/
│   ├── benchmarks/
│   │   └── expanded_v1/
│   │       ├── configs/
│   │       ├── raw/
│   │       ├── processed/
│   │       ├── labels/
│   │       ├── reports/
│   │       └── splits/
│   │
│   └── evaluation/
│
├── models/
│   └── isolation_forest.joblib
│
├── tests/
│   └── backend/
│       ├── test_app.py
│       ├── test_storage.py
│       ├── test_dataset.py
│       ├── test_ingestion.py
│       ├── test_feature_engineering.py
│       ├── test_anomaly_detection.py
│       ├── test_investigation.py
│       ├── test_prediction_runs.py
│       ├── test_response_workflow.py
│       └── ...
│
├── docs/
│   ├── architecture/
│   ├── engineering/
│   └── project-management/
│
├── .gitignore
├── .env.example
├── Dockerfile / backend Dockerfile
├── docker-compose.aws.yml
├── docker-compose.https.yml
├── nginx-https.conf
└── README.md
```

*Note: This is a representative organizational view, not a guarantee that every generated data directory or listed file is currently tracked in Git. Deployment filenames should be kept consistent with the actual repository.*

### 6.2 Backend Organization

The backend is organized around a single FastAPI application and a collection of focused service modules.

| Directory / File | Responsibility |
|---|---|
| `backend/app/main.py` | Application creation, API configuration, and route registration |
| `backend/app/core/` | Central configuration, logging, and application-level exceptions |
| `backend/app/services/` | Business logic, ingestion, storage, machine learning, investigation, and workflows |
| `backend/scripts/` | Dataset generation, feature generation, model and evaluation-related utilities |
| `backend/requirements.txt` | Production Python dependencies |
| `backend/requirements-dev.txt` | Development and testing dependencies |

The service modules separate responsibilities such as:

- Authentication and access control.
- Farm and flock configuration.
- CSV ingestion and observation processing.
- Feature engineering and anomaly detection.
- Prediction-run orchestration.
- AI-assisted investigation.
- Response and incident workflows.
- File-backed persistence and risk-assessment handling.

This organization keeps the application within one deployable backend while allowing individual responsibilities to be developed and tested separately.

### 6.3 Frontend Organization

The frontend follows a feature-oriented React structure.

| Directory | Responsibility |
|---|---|
| `frontend/src/app/` | Application routing and top-level application composition |
| `frontend/src/features/` | User-facing functionality organized by application feature |
| `frontend/src/layout/` | Shared application shell, navigation, and layout components |
| `frontend/src/lib/api/` | Centralized backend communication and API-specific clients |
| `frontend/src/` | Global styling and frontend application resources |
| `frontend/tests/` | Frontend component and workflow-related tests |

Feature-oriented organization makes it easier to locate and maintain functionality without mixing unrelated application screens and API logic.

### 6.4 Data and Model Organization

BrooderWatch separates datasets, benchmark artifacts, evaluation outputs, and trained model artifacts from application source code.

| Directory | Purpose |
|---|---|
| `data/raw/` | Source observation datasets |
| `data/processed/` | Processed feature data |
| `data/labels/` | Synthetic scenario and evaluation labels |
| `data/configs/` | Dataset and farm configuration files |
| `data/benchmarks/` | Expanded synthetic benchmark datasets and associated artifacts |
| `data/evaluation/` | Model evaluation and experiment outputs |
| `models/` | Persisted machine learning model artifacts |

The datasets and benchmark scenarios are synthetic. They support controlled development and evaluation, but they do not establish performance on real poultry farms.

Generated datasets, evaluation reports, and model artifacts should also be distinguished from source files when deciding what belongs in the Git repository.

### 6.5 Testing Organization

Tests are separated from application implementation.

- `tests/backend/` contains backend tests for application behavior, storage, ingestion, feature engineering, anomaly detection, authentication, investigation, and workflows.
- `frontend/tests/` contains frontend tests for selected user-interface and workflow behavior.

This separation supports independent backend and frontend verification while preserving a clear relationship between application modules and their tests.

### 6.6 Documentation Organization

The `docs/` directory separates technical architecture, implementation guidance, and project governance.

| Directory | Documentation Responsibility |
|---|---|
| `docs/architecture/` | System architecture, data contracts, and technology decisions |
| `docs/engineering/` | Engineering standards, implementation phases, workflows, and technical guidance |
| `docs/project-management/` | Decision records, implementation progress, phase acceptance, issues, and test results |

These documents provide engineering context beyond the README. Their implementation status must remain synchronized with the actual codebase.

### 6.7 Configuration and Generated Files

The repository distinguishes application configuration from local development state and generated artifacts.

Examples:

- `.env` contains environment-specific configuration and must not be committed.
- `.env.example` documents the expected configuration keys using placeholders.
- `.venv/` contains the local Python virtual environment.
- `node_modules/` contains installed frontend dependencies.
- `frontend/dist/` contains generated frontend build output.
- Python cache and test cache directories are generated locally.
- Model, dataset, and evaluation artifacts must follow explicit repository inclusion and reproducibility policies.

Credentials, private keys, deployment secrets, and real farm data must not be included in the public source repository.

### 6.8 Codebase Design Principles

The project organization follows these engineering principles:

1. **Separation of concerns:** Keep API composition, business logic, frontend features, and data processing responsibilities distinct.
2. **Modular backend:** Use focused service modules without unnecessary microservice deployment complexity.
3. **Feature-oriented frontend:** Group related screens and API functionality around application features.
4. **Testability:** Keep tests separate from implementation and make behavior independently verifiable.
5. **Reproducibility:** Distinguish source code from generated datasets, models, and evaluation outputs.
6. **Configuration safety:** Keep credentials and environment-specific settings outside committed application source.
7. **Documentation alignment:** Ensure architecture and implementation documentation describe the current system rather than obsolete plans.

The result is a codebase structured to support the current BrooderWatch MVP while leaving room for controlled architectural evolution.

## 07. Installation & Local Setup

This section describes how to prepare the BrooderWatch development environment and run the application locally.

The project consists of a FastAPI backend and a React-based frontend. Both can be developed independently and connected through the application's API interface.

### 7.1 Prerequisites

Install the following tools before starting development.

| Requirement | Purpose |
|---|---|
| Git | Clone and manage the source repository |
| Python 3.13 | Backend application and machine learning environment |
| Node.js 24 | Frontend development and build environment |
| npm | Frontend dependency management |
| Docker | Containerized application execution |
| Docker Compose | Multi-container deployment |
| Modern web browser | Access the application |

Python and Node.js versions should match the project's Docker and package configuration.

### 7.2 Clone the Repository

```bash
git clone https://github.com/talarijayakiran/BrooderWatch-Production-Ready-Poultry-Farm-Monitoring-and-AI-Anomaly-Detection.git

cd BrooderWatch-Production-Ready-Poultry-Farm-Monitoring-and-AI-Anomaly-Detection
```

### 7.3 Backend Setup

Create and activate a Python virtual environment.

**Windows PowerShell**

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3 -m venv .venv

source .venv/bin/activate
```

Install backend dependencies:

```bash
pip install --upgrade pip

pip install -r backend/requirements.txt

pip install -r backend/requirements-dev.txt
```

Create the local environment configuration from the example file:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS**

```bash
cp .env.example .env
```

Configure the required values in the local `.env` file.

Configuration includes:

- Gemini API credentials, if AI-assisted investigation is required.
- JWT signing secret.
- Optional Gemini model selection and fallback model settings.
- Other application settings supported by the backend configuration.

Never commit the populated `.env` file or share its secret values.

### 7.4 Frontend Setup

Open a separate terminal and navigate to the frontend directory.

```bash
cd frontend

npm install
```

Install the dependencies defined by the frontend package manifest and lockfile.

### 7.5 Running the Backend

From the repository root, with the Python virtual environment activated:

```bash
uvicorn app.main:app --app-dir backend --reload
```

The backend development server is available at:

```text
http://127.0.0.1:8000
```

The health endpoint is:

```text
http://127.0.0.1:8000/api/v1/health
```

FastAPI interactive API documentation is available at:

```text
http://127.0.0.1:8000/docs
```

### 7.6 Running the Frontend

From the `frontend/` directory:

```bash
npm run dev
```

Vite starts the frontend development server and prints the local URL in the terminal.

The frontend API configuration must point to the local backend or use the configured Vite development proxy.

### 7.7 Running Tests

Backend tests:

```bash
pytest tests/backend -v
```

Frontend tests:

```bash
cd frontend

npm test
```

Use the actual test scripts defined in `frontend/package.json`. The command above is illustrative and must be replaced if the repository uses a different test script.

Frontend production build:

```bash
npm run build
```

A successful build verifies TypeScript compilation and frontend bundling. It does not independently verify backend integration or application behavior.

### 7.8 Running with Docker

BrooderWatch also supports containerized execution.

Build and start the application using the repository's applicable Docker Compose configuration:

```bash
docker compose -f docker-compose.aws.yml up -d --build
```

Check container status:

```bash
docker compose -f docker-compose.aws.yml ps
```

View application logs:

```bash
docker compose -f docker-compose.aws.yml logs -f
```

Stop the application:

```bash
docker compose -f docker-compose.aws.yml down
```

The AWS Compose configuration is intended for the deployment environment. Local Docker execution may require the appropriate environment file, image-building context, and deployment configuration.

### 7.9 Important Setup Considerations

Before attempting a complete local run, verify the following:

- Required Python and Node.js versions are installed.
- Backend and frontend dependencies are installed successfully.
- Environment configuration is present and valid.
- Required synthetic dataset and model artifacts are available or regenerated using the supported project scripts.
- The backend storage directory is writable.
- The configured frontend API endpoint matches the running backend.
- Required external Gemini credentials are configured if investigation functionality is being exercised.

### 7.10 Local Development vs. Production Deployment

| Area | Local Development | Cloud Deployment |
|---|---|---|
| Backend | FastAPI development server | FastAPI in Docker |
| Frontend | Vite development server | Nginx serving production build |
| Configuration | Local `.env` | Server-side environment files |
| Storage | Local project storage | Persistent EC2 storage |
| Process management | Developer-managed processes | Docker Compose |
| Web access | Localhost | Public application hostname |
| HTTPS | Not required for basic local development | Configured through Nginx and TLS certificates |

Local development and production deployment are separate execution environments. Successful local execution does not automatically establish that the deployed application is healthy or secure.

### 7.11 Security Reminder

Never commit:

- `.env` or `.env.production`.
- API keys or JWT signing secrets.
- SSH private keys.
- TLS private keys and certificates.
- User passwords or authentication tokens.
- Real farm records containing sensitive information.

Use `.env.example` only for non-secret configuration placeholders.

## 08. Data Pipeline, ML Methodology, Evaluation, API Design & Security

BrooderWatch combines structured farm-data ingestion, feature engineering, machine-learning anomaly detection, evidence-grounded AI investigation, and authenticated API workflows.

This section explains how information moves through the application, how anomalies are generated and evaluated, and how application access is controlled.

### 8.1 End-to-End Data Pipeline

The application follows a structured processing pipeline:

```mermaid
flowchart TD
    A["Synthetic Farm Observation Dataset / CSV"] --> B["CSV Ingestion"]
    B --> C["Schema and Data Validation"]
    C --> D["Validated Observation Records"]
    D --> E["Feature Engineering"]
    E --> F["Processed Feature Data"]
    F --> G["Isolation Forest"]
    G --> H["Anomaly Predictions"]
    H --> I["Prediction Run Records"]
    I --> J["Farm Monitoring and Anomaly Review"]
    J --> K["Evidence-Grounded Investigation"]
    K --> L["Structured Investigation Output"]
    L --> M["Human Review and Response Workflow"]
```

The pipeline separates data ingestion, feature processing, model inference, investigation, and response handling.

### 8.2 Data Ingestion and Validation

BrooderWatch accepts farm observation data through CSV-based ingestion.

The ingestion workflow validates incoming data against the application's expected data contract before accepting it for downstream processing.

The implementation includes:

- Structured CSV parsing.
- Required-column validation.
- Data-type and value validation.
- Observation-level validation.
- Rejection of invalid ingestion batches according to the ingestion contract.
- Persistence of accepted data through the application's storage layer.

The implemented ingestion contract uses a 24-column observation schema.

The current demonstration dataset contains synthetic farm observations. Its values represent generated demonstration scenarios, not measurements collected from an operational poultry farm.

### 8.3 Feature Engineering

Raw observation records are transformed into numerical features suitable for machine-learning inference.

The feature-engineering workflow derives features from the available farm observations and their historical context.

The inspected implementation produces:

- 72 engineered features.
- 5 additional metadata columns.

Feature generation is kept separate from the anomaly-detection implementation so that data transformation and model inference can be tested independently.

The exact meaning and availability of each feature depend on the implemented observation schema and the data supplied to the application.

### 8.4 Machine Learning Anomaly Detection

**Algorithm: Isolation Forest**

BrooderWatch uses Scikit-learn's Isolation Forest for its initial anomaly-detection implementation.

Isolation Forest identifies observations that are easier to isolate from the learned data distribution.

The implemented model configuration includes:

| Parameter | Configuration |
|---|---|
| Algorithm | Isolation Forest |
| Number of estimators | 200 |
| Random seed | 42 |
| Contamination | `auto` |
| Parallel jobs | 1 |
| Missing-value handling | Median imputation |
| Training/evaluation strategy | Chronological 70/30 split |

The model is trained using the designated known-normal observations from the training period.

The persisted model artifact is loaded for prediction rather than retraining during each prediction request.

**Anomaly score interpretation**

The implementation derives its anomaly score from the negative Isolation Forest decision function.

A higher score indicates a more unusual observation relative to the learned distribution.

It is not:

- A probability of poultry disease.
- A percentage likelihood of mortality.
- A validated farm-risk score.
- A veterinary diagnosis.

The application keeps anomaly detection separate from farm-risk assessment. Where the required farm-specific configuration is unavailable, risk assessment remains in an insufficient-configuration state rather than manufacturing a risk value.

### 8.5 Evaluation Methodology

BrooderWatch includes controlled synthetic-data evaluation workflows.

The evaluation process is designed to examine model behavior using generated scenarios and designated evaluation datasets.

The repository includes evaluation-related components for:

- Anomaly-detection validation.
- Threshold calibration experiments.
- Expanded synthetic benchmark generation.
- Phase 04 validation.
- Phase 04 v2 experimental evaluation.

The evaluation methodology uses chronological data separation rather than randomly mixing historical observations across training and evaluation periods.

**Evaluation limitations**

The datasets and scenario labels are synthetic. They support reproducible experimentation under controlled conditions, but they do not establish generalization to real poultry farms.

Generated benchmark labels should also not be described as independently verified real-world ground truth.

Quantitative evaluation metrics should be reported only alongside their corresponding dataset, evaluation procedure, and reproducible result artifacts. No unverified performance percentage is claimed here.

### 8.6 Prediction Run Workflow

Prediction runs provide an application-level workflow for processing observations and reviewing generated predictions.

The workflow includes:

1. Selecting the applicable farm and flock context.
2. Processing the accepted observation data.
3. Generating model predictions.
4. Recording prediction-run information.
5. Persisting the resulting application records.
6. Making the results available to the monitoring and review workflow.

The implementation includes prediction-run orchestration, persistent records, idempotency handling, and in-process synchronization.

The current file-backed deployment uses a single backend worker. It is not designed for unrestricted concurrent multi-instance prediction processing.

### 8.7 AI-Assisted Investigation

BrooderWatch integrates Google's Gemini API through the Google GenAI SDK.

The investigator receives supplied observation and anomaly evidence and produces structured investigation output.

The output schema supports:

- Evidence references.
- Historical comparisons when available.
- Possible hypotheses.
- Recommended checks.
- Warnings and unknowns.
- Explicit limitations.
- Risk-assessment information.

The investigation implementation uses structured JSON output and requests provider-side non-storage through `store=False`.

The investigation is bounded by input validation and output validation.

The system is designed to reject unsupported medical diagnoses, treatment instructions, and autonomous equipment-control recommendations.

AI-generated hypotheses are not confirmed causes. The investigation output must remain grounded in the supplied evidence and explicitly identify missing information.

### 8.8 API Architecture

The backend exposes application functionality through a FastAPI application.

The API acts as the interface between the React frontend and backend services.

The application API responsibilities include:

| API Responsibility | Purpose |
|---|---|
| Authentication | User login and authenticated access |
| Farm configuration | Farm and flock-related application operations |
| Observation management | Farm observation access and processing |
| CSV ingestion | Accepting and validating observation datasets |
| Prediction runs | Initiating and retrieving prediction workflows |
| Investigation | Requesting structured AI-assisted investigation |
| Response workflows | Managing investigation and response-related records |
| Health checks | Exposing application health information |

The frontend uses a centralized API client to communicate with the backend.

In deployment, Nginx routes `/api/` requests to the internal FastAPI service.

### 8.9 Authentication and Authorization

BrooderWatch implements token-based authentication and farm-scoped access control.

The security implementation includes:

| Security Mechanism | Responsibility |
|---|---|
| JWT | Authentication token representation |
| HS256 | JWT signing algorithm |
| Argon2 | Password hashing |
| Token issuer and audience validation | Restricting accepted authentication tokens |
| Farm-scoped authorization | Restricting access to farm-specific resources |
| Pydantic validation | Validating structured API input |
| Secret configuration | Keeping signing secrets outside application source code |

The JWT configuration includes an application-specific issuer and audience.

Sensitive configuration values are handled through protected configuration mechanisms rather than being embedded directly into application code.

### 8.10 Storage and Data Protection

The application uses controlled file-backed persistence.

Its storage implementation provides:

- Application-specific storage locations.
- Path-traversal protection.
- Atomic file replacement.
- In-process synchronization where required.
- Restricted permissions for sensitive authentication storage on supported POSIX environments.

The current architecture uses local persistent storage and does not depend on a separately deployed relational database or distributed cache.

This keeps the MVP infrastructure simple, but it also creates concurrency, recovery, and horizontal-scaling limitations that must be considered before expanding deployment capacity.

### 8.11 API and Security Boundaries

The following boundaries are important to the system's operation:

1. Authentication does not automatically grant access to every farm; authorization remains farm-scoped.
2. Invalid or incomplete observation data must not silently become valid farm evidence.
3. Anomaly scores must not be presented as medical diagnoses or probability estimates.
4. AI investigation must not invent sensor readings, historical records, farm thresholds, or confirmed causes.
5. External AI provider availability is not guaranteed by the existence of an integration.
6. File-backed persistence and in-process coordination do not provide distributed multi-instance consistency.

These boundaries help keep the application transparent about what it can establish and what still requires human judgment.

### 8.12 Summary

The BrooderWatch processing and application architecture combines structured data ingestion, feature engineering, Isolation Forest inference, evidence-grounded AI investigation, authenticated APIs, and controlled response workflows.

The system demonstrates an integrated AI application workflow using synthetic poultry-farm data.

Its current evaluation evidence is experimental and synthetic. Real-farm validation, authoritative farm-specific risk calibration, and multi-instance scalability remain outside the demonstrated capabilities of this MVP.

## 09. Deployment, Production Configuration, Testing & Verification

BrooderWatch is deployed as a containerized web application using Docker, Docker Compose, Nginx, and AWS EC2.

The deployment approach keeps the backend and frontend in separate containers while using Nginx as the public web server and reverse proxy.

### 9.1 Production Deployment Architecture

The production deployment follows this architecture:

```mermaid
flowchart TD
    U["User Browser"] --> DNS["Application Domain"]
    DNS --> HTTPS["HTTPS / TLS"]
    HTTPS --> NGINX["Nginx Frontend Container"]

    NGINX --> UI["React Production Build"]
    NGINX --> API["API Reverse Proxy"]

    API --> BACKEND["FastAPI Backend Container"]
    BACKEND --> STORAGE["Persistent Local File Storage"]
    BACKEND --> MODEL["Persisted ML Model Artifact"]

    subgraph AWS["AWS EC2 - Ubuntu 24.04 LTS"]
        NGINX
        BACKEND
        STORAGE
        MODEL
    end

    COMPOSE["Docker Compose"] -.-> NGINX
    COMPOSE -.-> BACKEND
```

The deployment uses one EC2 instance to host the application containers.

### 9.2 Cloud Infrastructure

The deployed environment uses the following infrastructure:

| Component | Configuration |
|---|---|
| Cloud Provider | Amazon Web Services |
| Compute | Amazon EC2 |
| Operating System | Ubuntu 24.04 LTS |
| Instance Type | t3.small |
| CPU | 2 vCPU |
| Memory | Approximately 2 GiB |
| Root Storage | 20 GiB encrypted gp3 EBS |
| Container Runtime | Docker |
| Container Management | Docker Compose |
| Web Server | Nginx |
| Backend Framework | FastAPI |

The deployment intentionally uses a single-instance architecture to limit infrastructure complexity and operating costs.

### 9.3 Containerization

The application uses separate container images for the backend and frontend.

**Backend container**

- Python-based runtime.
- FastAPI application.
- Application dependencies.
- Persisted model artifact.
- Persistent application storage.
- Internal API service.

**Frontend container**

- Node-based frontend build stage.
- Production React build output.
- Nginx web server.
- Frontend delivery and backend API reverse proxy.

The backend is configured with a single Uvicorn worker to avoid introducing unsupported multi-worker coordination over the file-backed application state.

### 9.4 Network and Service Exposure

The deployment separates public web traffic from internal backend communication.

| Port | Purpose | Exposure |
|---|---|---|
| 22 | SSH administration | Restricted to an authorized source IP |
| 80 | HTTP access and redirect handling | Public |
| 443 | HTTPS application access | Public |
| 8000 | FastAPI backend | Internal container communication |

The backend application port is not intended to be directly exposed to the public internet.

Nginx receives web requests and forwards applicable API requests to the backend container.

### 9.5 HTTPS and TLS Configuration

The application uses a domain-based HTTPS configuration.

The HTTPS deployment includes:

- Domain-based virtual host configuration.
- TLS certificate and private-key configuration.
- HTTP-to-HTTPS redirection for the configured hostname.
- ACME challenge handling for certificate validation.
- Reverse proxy routing to the backend.
- Frontend single-page application delivery.

Let's Encrypt is used for the TLS certificate.

Certificate renewal must also reload the Nginx service so that the renewed certificate becomes active without requiring an unnecessary application rebuild.

### 9.6 Application Configuration

Deployment-specific configuration is maintained outside the source code.

The backend reads its configuration from environment variables and environment files.

Sensitive values include:

- Gemini API credentials.
- JWT signing secret.
- Other environment-specific settings.

Production secrets must remain on the server and must not be committed to the public repository.

### 9.7 Persistent Application Storage

The deployment uses local persistent storage backed by the EC2 root EBS volume.

Application records and prediction-related state are maintained through the file-backed storage implementation.

The ML model artifact is also available to the backend container.

The current deployment does not implement a separate S3 backup pipeline or distributed database service.

Consequently, backups and recovery must be addressed as explicit operational responsibilities rather than assumed to exist.

### 9.8 Deployment Verification

The following deployment observations were recorded during the deployment workflow:

| Verification | Recorded Result |
|---|---|
| EC2 instance health checks | 3/3 passed |
| Backend health endpoint | HTTP 200 |
| Public application HTTP endpoint | HTTP 200 |
| Public backend health through Nginx | HTTP 200 |
| Domain-based HTTP endpoint | HTTP 200 |
| Domain-based health endpoint | HTTP 200 |
| Let's Encrypt certificate issuance | Successful |
| Certificate expiry | 18 March 2027 |

The backend health endpoint returns:

```json
{
  "status": "ok",
  "application": "BrooderWatch",
  "version": "0.1.0"
}
```

**Verification boundary:** These recorded results establish that the corresponding checks succeeded when performed. They do not establish continuous availability, load capacity, disaster recovery, or production SLA compliance.

The final HTTPS renewal and reload workflow must be independently verified before claiming that automatic certificate renewal has been fully validated.

### 9.9 Backend Testing

The backend test suite covers important application responsibilities.

Test areas include:

- Application initialization.
- File storage.
- Dataset generation and validation.
- CSV ingestion.
- Feature engineering.
- Anomaly detection.
- Threshold calibration and evaluation.
- Authentication.
- Investigation validation.
- Prediction-run processing.
- Response workflow behavior.

These tests are intended to verify individual components and application-level workflows.

Historical test reports should be distinguished from the latest test execution. Test counts and pass rates must only be published when they correspond to an identified test run and code state.

### 9.10 Frontend Testing

Frontend verification covers selected application behavior and production build validation.

The frontend testing workflow includes:

- Application component testing.
- Prediction-run state and workflow tests.
- Response workflow tests.
- TypeScript compilation.
- Production bundling.

The production build command is:

```bash
npm run build
```

A successful production build confirms that the configured frontend compilation and bundling steps complete. It does not independently prove that every frontend workflow works correctly against the deployed backend.

### 9.11 Operational Limitations

The current deployment has several explicit operational constraints:

| Area | Current Constraint |
|---|---|
| Compute | Single EC2 instance |
| Backend processing | Single worker |
| Persistence | Local file-backed storage |
| Scaling | No multi-instance coordination |
| Availability | Single-instance dependency |
| Recovery | No implemented automated S3 backup pipeline |
| Observability | No deployed Prometheus/Grafana monitoring stack |
| Database | No external database service |
| AI provider | External Gemini service dependency |

These limitations are consistent with the current MVP architecture and should be considered before increasing workload or user concurrency.

### 9.12 Deployment Philosophy

BrooderWatch uses a deliberately small deployment architecture.

The objective is to demonstrate a complete application deployment without adding infrastructure components that the current workload does not require.

Future deployment improvements should be introduced when supported by measurable needs such as higher concurrency, stronger recovery guarantees, operational monitoring requirements, and increased data volume.

## 10. Limitations, Future Roadmap & Conclusion

### Current Limitations

BrooderWatch is a working software demonstration, not a validated commercial poultry-health or farm-management system.

- **Synthetic and unverified data:** The demonstration dataset is synthetic. Imported CSV records whose origin has not been verified are explicitly identified as unverified.
- **No live sensor integration:** The current demonstration relies on stored observations and CSV ingestion, not a deployed network of farm sensors.
- **No authoritative farm-risk thresholds:** Farm-specific thresholds have not been configured. The application must not be interpreted as providing a validated farm-health score.
- **Experimental anomaly detection:** Isolation Forest identifies records that appear unusual relative to its training data. Anomaly scores are not probabilities, diagnoses, or percentages of farm risk.
- **AI investigation limitations:** AI-generated explanations are advisory and depend on the quality and completeness of supplied evidence. They require human review.
- **Operational scope:** The current deployment is a single-instance demonstration. It does not provide multi-farm production-scale infrastructure, automated durable off-site backups, or a fully validated disaster-recovery process.
- **No veterinary diagnosis:** BrooderWatch does not diagnose diseases, prescribe treatment, or replace qualified poultry professionals.

### Future Roadmap

The following are potential future improvements and are not claimed as implemented:

1. Validate the data pipeline with real poultry-farm records collected with appropriate authorization.
2. Integrate environmental and resource-monitoring sensors.
3. Establish farm-specific configuration and validated threshold-management workflows with domain experts.
4. Improve anomaly evaluation using representative real-world datasets and documented validation procedures.
5. Strengthen backup, recovery, monitoring, and deployment reliability.
6. Evaluate scalability and multi-farm isolation before expanding beyond the current single-instance design.

### Live Application

**Application:** [https://brooderwatch.ddnsfree.com](https://brooderwatch.ddnsfree.com)

A demonstration environment is available for recruiters, hiring managers, and technical reviewers. Access should be provided through a dedicated demo account with synthetic data. Administrator credentials are not published in this repository.

### Screenshots

The application screenshots are available in [`assets/images/`](assets/images/).

| Application area | Screenshot |
|---|---|
| Landing page | `01-landing-page.png` |
| Overview dashboard | `02-overview-dashboard.png` |
| Farm monitoring | `03-farm-monitoring-overview.png` |
| Flock and resource metrics | `04-flock-and-resource-metrics.png` |
| Stored observations | `05-stored-observations-table.png` |
| Production and anomalies | `06-production-and-anomalies.png` |
| Batch anomaly predictions | `07-batch-anomaly-predictions.png` |
| AI investigation | `08-ai-investigation-summary.png` |
| Investigation explanations | `09-investigation-explanations-and-checks.png` |

## Conclusion

BrooderWatch demonstrates how farm observations, operational measurements, machine-learning-based anomaly detection, and evidence-grounded AI investigation can be brought together in a single application.

The project focuses on a practical engineering principle: **identify unusual patterns, preserve the supporting evidence, communicate uncertainty, and support informed human decisions.**

Rather than presenting an anomaly as a confirmed poultry-health problem, BrooderWatch makes the underlying observations and limitations visible so that a farm operator can investigate further.

The current implementation establishes a foundation for further validation with real farm data, domain expertise, and operational feedback.

### Development & AI Tool Disclosure

AI-assisted engineering tools were used throughout the development process to support technical reasoning, implementation, debugging, and documentation.

| Category | Tools | Purpose |
|---|---|---|
| AI-assisted development | ChatGPT, GitHub Copilot | Technical reasoning, architecture planning, coding assistance, debugging, code review, and documentation. |
| Application AI integration | Google GenAI SDK, Gemini | Evidence-grounded investigation and structured AI-generated responses. |
| Backend development | Python, FastAPI, Pydantic | Backend APIs, application logic, validation, and data processing. |
| Frontend development | React, TypeScript, Vite | Interactive web application and user interface. |
| Machine learning | scikit-learn, Isolation Forest, NumPy, Pandas | Feature processing, anomaly detection, and data analysis. |
| Data storage | JSON, JSONL, CSV | File-based application data, observations, and records. |
| Containerization | Docker, Docker Compose, Nginx | Application containerization, service orchestration, and reverse proxy configuration. |
| Cloud infrastructure | AWS EC2, Ubuntu Linux | Hosting and deployment of the application. |
| Version control | Git, GitHub | Source-code management and repository collaboration. |

AI tools assisted the development process; the resulting implementation, engineering decisions, testing, and deployment were subject to developer review.
