# ANVAYA SAṂHATI — Eight-Repository Integration Matrix

**Document Version:** 1.0.0  
**Date:** November 2026  
**Project:** ANVAYA SAṂHATI  
**Target Repository:** `B:\VS CODE\TY\EDAI` (`feature/unified-hospital-os`)  
**Reference Clones Location:** `B:\VS CODE\TY\TRAIL FOR EDAI\ANVAYA-REFERENCE-REPOS`

---

## 1. Overview & Integration Philosophy

ANVAYA SAṂHATI synthesizes capabilities from eight open-source and reference codebases into a single, cohesive, production-grade Hospital Operating System. 

> [!IMPORTANT]
> **Code Integrity Guarantee:** No unlicensed or restrictive third-party code was copied verbatim into ANVAYA. Where reference projects provided architectural inspiration (e.g. SimPy simulation, MLOps gating, or multi-agent planning), ANVAYA independently implemented native Python/FastAPI/TypeScript equivalents tailored to its unified PostgreSQL relational schema.

---

## 2. Detailed Repository Matrix

### 2.1. vitalit-os

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | Next.js 14, Tailwind CSS, TypeScript, Supabase |
| **License** | MIT License (by basedavishkar) |
| **Concepts Studied** | Modern clinical dashboard aesthetics, patient directory UI ergonomics, sidebar layout, stat cards |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | Clean executive dashboard patterns and responsive navigation structure |
| **Independently Implemented** | Full React/TypeScript UI shell, role-based navigation guards, and API data-fetching services |
| **Integration Location** | `frontend/src/components/layout/Sidebar.tsx`, `AppShell.tsx`, `CommandCenter.tsx` |
| **Functional Verification** | Verified in Running App (loads live metrics via `/api/v1/dashboard/summary`) |
| **Unused Components** | Cloud Supabase backend clients, mock authentication hooks, serverless edge functions |

---

### 2.2. hospital-mgmt-system (SwasthayaSeva)

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | React 19, Node.js, Express, tRPC, MySQL, Prisma |
| **License** | No LICENSE file in repo (README claims MIT) — treated with caution |
| **Concepts Studied** | Hospital RBAC role definitions (Admin, Doctor, Nurse, Receptionist, Pharmacist, Lab Tech), comprehensive bed allocation, ward rosters, OPD consultation queues |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | Permission matrix hierarchy and multi-stage bed lifecycle state machine |
| **Independently Implemented** | SQLAlchemy 2.0 ORM models, FastAPI route handlers, appointment booking with conflict checking |
| **Integration Location** | `backend/app/api/v1/appointments.py`, `app/models/bed.py`, `app/services/bed_state_machine.py`, `frontend/src/pages/AppointmentsPage.tsx`, `DoctorsPage.tsx` |
| **Functional Verification** | Verified in Running App; 0 build errors; conflict detection validated |
| **Unused Components** | MySQL raw migrations, tRPC client wrappers, Express middleware |

---

### 2.3. Hospilot

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | React, FastAPI, Multi-Agent DAG Planner |
| **License** | MIT License — Copyright (c) 2026 Carer Healthcare AI |
| **Concepts Studied** | 13 specialized operational hospital agents, goal-driven DAG execution pipeline, human-in-the-loop approval gates for high-stakes medical interventions |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | The 13 hospital agent roles, tool definitions, and pipeline session DAG representation |
| **Independently Implemented** | Native Python agent registry, heuristic DAG planner with topological sort, and interactive `@xyflow/react` compatible frontend canvas |
| **Integration Location** | `backend/app/services/agents/registry.py`, `backend/app/services/agents/planner.py`, `backend/app/api/v1/agents.py`, `frontend/src/pages/AgentCanvasPage.tsx` |
| **Functional Verification** | Unit Tested (`TestAgentRegistry`, `TestPipelinePlanner` — 8/8 tests pass) and verified in UI |
| **Unused Components** | Legacy LangChain orchestrators, unconstrained LLM calls that bypass database RBAC |

---

### 2.4. Hospital-Digital-Twin

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | Python 3, SimPy, Scikit-learn (GradientBoostingRegressor), ECharts |
| **License** | No LICENSE file (Academic project for "AI for Health" exam by Samir MAHAMAT SALEH et al.) |
| **Concepts Studied** | Discrete-event simulation (DES) of patient arrivals through ER, ICU, and Ward; boarding bottleneck dynamics; 24-hr peak ICU load forecasting |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | SimPy stochastic process queue model and GBR quantile regression for p10/p50/p90 load forecasting |
| **Independently Implemented** | Clean Python simulation service (`simulation.py`) with analytical queue fallback, peak ICU forecaster (`forecaster.py`), and FastAPI endpoints |
| **Integration Location** | `backend/app/services/digital_twin/simulation.py`, `forecaster.py`, `backend/app/api/v1/digital_twin.py`, `frontend/src/pages/DigitalTwinPage.tsx` |
| **Functional Verification** | Unit Tested (`TestDigitalTwinSimulation` — 4/4 tests pass) and verified in UI |
| **Unused Components** | Monolithic CLI scripts, local static HTML file dumps |

---

### 2.5. autonomous-ml

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | Python, FastAPI, Evidently AI, Scikit-learn, MLflow, Airflow, Docker Compose |
| **License** | No LICENSE file (Portfolio/educational project by user ajitashwath) |
| **Concepts Studied** | Central MLOps model registry, zero-downtime hot-swapping, Evidently distribution drift metrics, McNemar exact statistical significance test for candidate model promotion |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | McNemar statistical gating logic ($p < 0.05$ threshold) and continuous drift score monitoring |
| **Independently Implemented** | Native unified inference gateway supporting ANVAYA's 5 clinical models + peak ICU forecaster, drift detector, feedback capture |
| **Integration Location** | `backend/app/ml/registry.py`, `inference_gateway.py`, `drift_detector.py`, `backend/app/api/v1/ml_ops.py`, `frontend/src/pages/MLOpsDashboardPage.tsx` |
| **Functional Verification** | Unit Tested (`TestMLOpsInferenceGateway`, `TestDriftAndMcNemarGate` — 7/7 tests pass) |
| **Unused Components** | Heavy Airflow DAG daemon, external MLflow tracking server, Docker-compose dependencies |

---

### 2.6. medplum

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | Node.js, TypeScript, PostgreSQL, FHIR R4 Core |
| **License** | Apache License 2.0 |
| **Concepts Studied** | HL7 FHIR R4 standard schemas for `Patient` and `Observation` (LOINC-coded vitals), national interoperability patterns |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | Resource schema mapping specifications for FHIR R4 compliance |
| **Independently Implemented** | Lightweight, high-performance FHIR R4 JSON facade translating ANVAYA PostgreSQL relational records into valid FHIR JSON |
| **Integration Location** | `backend/app/services/fhir/facade.py`, `backend/app/api/v1/fhir_consent.py` |
| **Functional Verification** | Unit Tested (`TestFHIRFacade` — 3/3 tests pass) |
| **Unused Components** | Medplum standalone Node server, AWS CDK deployment scripts |

---

### 2.7. ConsentMD

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | React, Hyperledger Fabric, Solidity/Chaincode, Node.js |
| **License** | No LICENSE file (Research project on telemedicine consent) |
| **Concepts Studied** | Patient-directed data disclosure policies (grant/revoke per department), tamper-evident cryptographic audit trail |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | Cryptographic hash-chain linking concept for immutable consent audits |
| **Independently Implemented** | In-database SHA-256 cryptographic hash-chain ledger (`record_hash = SHA256(prev_hash + patient_id + action + ts)`), eliminating Hyperledger Fabric overhead |
| **Integration Location** | `backend/app/services/consent/ledger.py`, `backend/app/api/v1/fhir_consent.py`, `frontend/src/pages/ConsentManagementPage.tsx` |
| **Functional Verification** | Unit Tested (`TestCryptographicConsentLedger` — 4/4 tests pass) and verified in UI |
| **Unused Components** | Hyperledger Fabric network configuration, Go chaincode, Azure VM deployment harness |

---

### 2.8. FLIP

| Attribute | Detail |
| :--- | :--- |
| **Original Tech Stack** | Python, PyTorch, PySyft, FastAPI |
| **License** | Apache License 2.0 |
| **Concepts Studied** | Consortium Trust Node architecture for cross-hospital collaborative model training without moving raw PHI |
| **Code Directly Copied** | **None** |
| **Architecture Adapted** | Trust Node boundaries and Differential Privacy parameters ($\epsilon = 1.25$, FedAvg + SecAgg+) |
| **Independently Implemented** | On-premise institutional trust node service (`node.py`) ready for consortium federation |
| **Integration Location** | `backend/app/services/federated/node.py` |
| **Functional Verification** | Unit Tested (`TestFederatedLearning` — 4/4 tests pass) |
| **Unused Components** | Distributed PySyft network daemons, multi-party computation coordinator |

---

## 3. Synthesis Summary

All eight reference repositories have been systematically audited, conceptually distilled, and cleanly integrated into ANVAYA SAṂHATI under one unified identity, database, and API structure.
