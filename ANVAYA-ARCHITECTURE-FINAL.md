# ANVAYA SAṂHATI — Master Final Architecture

**Document Version:** 1.0.0  
**Project:** ANVAYA SAṂHATI — AI-Powered Hospital Operating System  
**Date:** November 2026  
**Primary Repository:** `B:\VS CODE\TY\EDAI` (`feature/unified-hospital-os`)  

---

## 1. Architectural Principles

ANVAYA SAṂHATI is engineered as a **Modular Monolith with Service Enclaves**, built on seven fundamental design principles:

1. **Single Pane of Glass:** One unified React 19 application shell hosting all clinical, operational, and AI interfaces.
2. **Unified Patient Master Identity:** A single canonical identifier (`ANVAYA-PID`) shared across OPD, IPD, Laboratory, Pharmacy, Billing, AI Models, FHIR interoperability, and Consent.
3. **Common Relational Foundation:** Single source of truth in PostgreSQL (Neon serverless cloud) ensuring strict ACID compliance.
4. **Hierarchical RBAC:** Granular role-based permissions enforced at the FastAPI route dependency level (`require_permission(...)`).
5. **Human-in-the-Loop AI:** Autonomous agents propose plans; high-consequence medical and operational actions require explicit clinician authorization.
6. **Immutable Cryptographic Audit:** Cryptographic hash-chaining of consent actions and comprehensive event logging.
7. **Standards-First Interoperability:** Native translation to HL7 FHIR R4 JSON schemas.

---

## 2. Technology Stack

| Domain | Technology | Version | Purpose |
| :--- | :--- | :--- | :--- |
| **Backend Core** | FastAPI / Python | 3.10.19 | High-performance asynchronous REST API server |
| **ORM & Relational DB**| SQLAlchemy / PostgreSQL | 2.0+ / Neon | Relational persistence, connection pooling, ACID transactions |
| **Frontend Framework** | React / TypeScript | 19.0 / 5.5+ | Single-page application UI |
| **Build & Tooling** | Vite / Tailwind CSS | 8.3 / 4.0 | Fast HMR, optimized production bundling |
| **Data Querying** | TanStack React Query | 5.0+ | Server-state synchronization, caching, polling |
| **Discrete Simulation**| SimPy | 4.1.2 | Stochastic queuing simulation of ER, ICU, and Ward |
| **Clinical Machine Learning**| Scikit-learn / Joblib | 1.3+ | 5 trained clinical models + GBR Peak ICU forecaster |
| **Drift & Governance** | Evidently AI / Scikit | Integrated | Feature distribution drift detection, McNemar hypothesis gating |
| **Interoperability** | HL7 FHIR R4 Specification | 4.0.1 | Standard healthcare JSON data exchange |
| **Cryptography** | Python `hashlib` (SHA-256)| Standard | In-database tamper-evident consent audit ledger |

---

## 3. High-Level System Architecture

```mermaid
graph TD
    User["Clinicians, Nurses, Admins, Patients"] -->|HTTPS / WSS| WebUI["ANVAYA Frontend (React 19 + Vite)"]
    
    subgraph Frontend ["Unified Application Shell"]
        WebUI --> Nav["Central Sidebar & TopBar"]
        Nav --> CC["Command Center"]
        Nav --> Clinical["Clinical Workspaces (Doctor, Nurse, Reception)"]
        Nav --> Ops["Hospital Operations (Beds, Admissions, Appointments)"]
        Nav --> Ancillary["Ancillary (Lab, Pharmacy, Billing, Insurance)"]
        Nav --> AIWidgets["AI Enclaves (Digital Twin, Agents, MLOps, Consent)"]
    end

    WebUI -->|REST /api/v1 (Port 8010)| Gateway["FastAPI API Gateway"]

    subgraph Backend ["FastAPI Core Platform (Modular Monolith)"]
        Gateway --> AuthMiddleware["Auth & RBAC Middleware (JWT)"]
        
        AuthMiddleware --> CoreRouters["Core Clinical Routers\n(patients, admissions, beds, clinical)"]
        AuthMiddleware --> AncillaryRouters["Ancillary Routers\n(lab, pharmacy, billing, insurance, discharge)"]
        AuthMiddleware --> AIRouters["AI & Intelligence Enclaves\n(simulation, agents, ml_ops, fhir_consent)"]

        subgraph ServiceLayer ["Specialized Domain Engines"]
            AIRouters --> SimPyEngine["SimPy Digital Twin\n(ER/ICU Queue & Boarding Model)"]
            AIRouters --> GBRForecaster["ICU Demand Forecaster\n(Gradient Boosting Regressor)"]
            AIRouters --> AgentPlanner["Hospilot Agent DAG Planner\n(13 Agents + Human Approval Gates)"]
            AIRouters --> MLOpsGateway["MLOps Inference Gateway\n(5 Models + McNemar Gate + Drift)"]
            AIRouters --> FHIRFacade["FHIR R4 Facade\n(Patient & Observation Schemas)"]
            AIRouters --> ConsentLedger["Cryptographic Consent Ledger\n(SHA-256 Hash Chain)"]
            AIRouters --> TrustNode["Federated Trust Node\n(FLIP Architecture Stub)"]
        end
    end

    CoreRouters --> DB[(PostgreSQL Database\nNeon Serverless)]
    AncillaryRouters --> DB
    AIRouters --> DB
```

---

## 4. API Layer Organization (`/api/v1`)

Mounted in [`backend/app/api/router.py`](file:///B:/VS%20CODE/TY/EDAI/backend/app/api/router.py):

| Prefix | Router Module | Primary Operations |
| :--- | :--- | :--- |
| `/auth` | `auth.py` | Login, JWT token generation, refresh, user session |
| `/users` | `users.py` | User management, role assignment |
| `/organization` | `organization.py` | Hospitals, branches, clinical wards, beds |
| `/patients` | `patients.py` | Central patient registry, `ANVAYA-PID` generation |
| `/encounters` | `encounters.py` | Encounter lifecycle tracking (Outpatient/Inpatient) |
| `/admissions` | `admissions.py` | IPD admissions, bed allocation, discharge requests |
| `/beds` | `beds.py` | Bed inventory, state machine transitions |
| `/clinical` | `clinical.py` | Clinical timelines, event logging, patient 360 |
| `/vitals` | `vitals.py` | Vital signs capture (HR, BP, SpO2, Temp, RR) |
| `/notes` | `notes.py` | Doctor and nursing clinical notes |
| `/dashboard` | `dashboard.py` | Command Center operational summary queries |
| `/audit-logs` | `audit.py` | Comprehensive immutable audit trail |
| `/laboratory` | `laboratory.py` | Orders, specimen collection, result verification |
| `/pharmacy` | `pharmacy.py` | Inventory, batch tracking, prescriptions, dispensing |
| `/billing` | `billing.py` | Invoicing, payments, accounts receivable |
| `/insurance` | `insurance.py` | Insurance claims, TPA pre-authorization |
| `/discharges` | `discharge.py` | Multi-disciplinary discharge signoffs |
| `/portal` | `portal.py` | Patient-facing self-service access |
| `/ai` | `ai.py` | Legacy risk prediction endpoints |
| `/simulation` | `digital_twin.py`| SimPy runs, what-if scenarios, ICU peak forecast |
| `/agents` | `agents.py` | 13-agent catalog, DAG pipeline execution, approvals |
| `/ml` | `ml_ops.py` | Model registry, inference, drift metrics, feedback |
| `/fhir` | `fhir_consent.py`| HL7 FHIR R4 JSON schemas (`Patient`, `Observation`)|
| `/consent` | `fhir_consent.py`| Cryptographic consent grant/revoke, chain verification |
| `/appointments` | `appointments.py`| Doctor roster, OPD slots, conflict validation |

---

## 5. Security, RBAC & Identity Architecture

1. **Authentication:** Stateless JSON Web Tokens (JWT) signed with HS256 secret.
2. **Role Hierarchy:**
   - `ADMIN`: Full system administrative and governance rights.
   - `DOCTOR`: Clinical notes, diagnostic orders, prescriptions, discharge signoff.
   - `NURSE`: Vitals entry, specimen collection, medication administration, bed turnover.
   - `RECEPTIONIST`: Patient registration, appointment booking, encounter initiation.
   - `PHARMACIST`: Medication inventory, batch issuance, prescription dispensing.
   - `LAB_TECHNICIAN`: Specimen logging, test execution, result entry.
3. **Data Integrity:** Foreign key constraints link encounters, admissions, lab orders, prescriptions, and invoices directly to the canonical patient ID (`patient.id`).
