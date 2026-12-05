# ANVAYA SAṂHATI — Technical Gaps & Limitations Report

**Project:** ANVAYA SAṂHATI — AI-Powered Hospital Operating System  
**Document Version:** 2.0.0 (Post-Local Migration)  
**Date:** November 2026  
**Repository:** `B:\VS CODE\TY\EDAI` (`feature/unified-hospital-os`)  

---

## 1. Resolved Infrastructure Gaps

The primary gap identified in earlier audits—reliance on an external cloud database and failure of the local integration test harness—has been **100% resolved**:

| Previous Gap | Resolution Applied | Verification Evidence |
| :--- | :--- | :--- |
| **Neon Cloud Dependency** | Migrated to local PostgreSQL 16.6 (`127.0.0.1:5432`) | Complete 49-table schema and 200-patient dataset migrated to `anvaya_samhati` |
| **Integration Test Blocker** | Local `anvaya_test` database created and initialized | All 63 backend tests pass in single test run (`pytest tests/`) |
| **Command Center Error** | Fixed Vite dev proxy port (8010) and backend CORS | Live database metrics load in under 15ms |

---

## 2. Workstream-Specific Architectural Boundaries (Academic Prototype Scope)

The following items are intentional architectural boundaries reflecting the prototype scope of ANVAYA SAṂHATI:

### 2.1. Workstream B — Hospital Digital Twin
- **Simulation Scope:** Models emergency room, ICU, and general ward patient queuing dynamics. Outpatient surgical theatres, catheterization labs, or specialized imaging modalities (MRI/CT) are not included in the discrete-event model.
- **Model Calibration:** Peak ICU load forecasting uses quantile Gradient Boosting trained on synthetic/historical distribution profiles. It requires retraining and calibration against real institutional time-series before clinical utility.

### 2.2. Workstream C — Agentic AI Orchestration
- **Heuristic DAG Planner:** The pipeline planner in `app/services/agents/planner.py` uses heuristic pattern matching to construct operational workflows rather than unconstrained LLM prompt completions. This is an intentional safety design to prevent hallucinations and RBAC bypass in hospital environments.
- **Human Approval Delivery:** The human approval gate is currently exposed via API endpoints and an interactive modal UI. In real hospitals, this would integrate with hospital pager systems, WhatsApp Business APIs, or SMS gateways.

### 2.3. Workstream D — Central MLOps Platform
- **Drift Monitoring:** Evidently AI metric computation is implemented using statistical summaries (Kolmogorov-Smirnov distance approximations). In high-volume clinical deployments, a dedicated stream processor (e.g. Apache Flink or Kafka) would feed real-time feature distributions.
- **Automated Retraining Daemon:** When drift is detected, the system flags the model and logs retraining recommendations. Automated retraining jobs (Airflow DAG triggers) are stubbed out to prevent uncontrolled compute expenditure on developer machines.

### 2.4. Workstream E — FHIR Interoperability & Cryptographic Consent
- **FHIR Facade vs Full Server:** ANVAYA implements an HL7 FHIR R4 JSON facade for core resources (`Patient`, `Observation`). It does not deploy the full 300+ resource Medplum HAPI-FHIR backend, which would introduce excessive infrastructure overhead.
- **In-Database SHA-256 Ledger vs Hyperledger Fabric:** ConsentMD originally used Hyperledger Fabric with CouchDB. ANVAYA replaced this with an in-database SHA-256 cryptographic hash-chain (`consent_hash_ledger`). While mathematically tamper-evident, it runs within PostgreSQL rather than across a multi-organization Byzantine fault-tolerant blockchain network.

### 2.5. Workstream F — Federated Learning
- **Consortium Trust Node Stub:** The federated learning module (`app/services/federated/node.py`) establishes the institutional boundary and schema for privacy-preserving AI. A live cross-hospital federation requires multiple independent hospital server instances and a secure central aggregation coordinator, which cannot be deployed within a single local workstation.

---

## 3. Ancillary Healthcare Capabilities (Out of Prototype Scope)

| Capability | Current State | Production Requirement |
| :--- | :--- | :--- |
| **DICOM / PACS Imaging** | Not implemented | Orthanc or dcm4chee PACS server with Cornerstone.js viewer |
| **ABDM M1/M2/M3 Sandbox** | Architectural mapping ready | National Health Authority (NHA) gateway certificate and milestone sandbox |
| **IoT Medical Device Telemetry** | Simulated via API | HL7 v2 / MQTT gateway for bedside ICU monitors and ventilators |
| **Barcode / RFID Scanning** | Manual text entry | Hardware handheld 2D barcode scanner integration for meds/specimens |
| **Payment Gateway Integration**| Simulated payment tracking | Razorpay / Stripe Indian UPI API integration |

---

## 4. Summary Conclusion

With local PostgreSQL 16.6 fully operational on `127.0.0.1:5432`, all 63 unit and integration tests passing, the Command Center displaying live local metrics, and zero runtime internet dependencies, ANVAYA SAṂHATI operates as a 100% self-contained, offline-capable academic hospital operating system.
