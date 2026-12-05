# ANVAYA SAṂHATI — Problem Statement & Objectives

---

## 1. Problem Statement

Hospitals are complex socio-technical systems operating under severe time constraints, high uncertainty, and critical life-and-death consequences. Despite decades of digitization, the contemporary hospital software landscape suffers from acute pathologies:

1. **Information Silos & Data Fragmentation:** Hospitals routinely deploy disparate commercial applications—one for reception and billing, another for EHR notes, an isolated Laboratory Information System (LIS), a separate Pharmacy Inventory Management System, and ad-hoc spreadsheets for bed allocation. Consequently, clinicians spend up to 40% of their shifts manually transcribing data between disconnected portals.
2. **Invisible Boarding Bottlenecks:** Emergency department (ED) overcrowding is rarely caused by high arrival volumes alone; rather, it is driven by *boarding delays*—where admitted patients occupy emergency stretchers because intensive care unit (ICU) and general inpatient beds are fully occupied. Conventional hospital management software offers only static retrospective dashboards, completely failing to anticipate impending bed saturation or simulate the cascading impact of surges.
3. **Black-Box AI Without Operational Governance:** Machine learning research has generated thousands of published clinical prediction models (e.g., sepsis alerts, mortality risk, readmission likelihood). However, fewer than 5% ever achieve operational clinical deployment. When deployed, they run as standalone scripts without systematic drift detection, statistical validation gates against performance regression, or standardized feedback capture from attending physicians.
4. **Lack of Safe Operational Automation:** While large language models (LLMs) and autonomous agents show promise, deploying autonomous agents without strict human authorization gates in a healthcare environment introduces immense liability and patient safety risks.
5. **Compromised Patient Consent & Regulatory Compliance:** Patient health records are frequently shared across hospital departments or external research trials without verifiable, tamper-evident audit trails, violating patient autonomy and international data protection standards (such as HIPAA, GDPR, and India's DPDP Act).

---

## 2. Project Objectives

The overarching objective of **ANVAYA SAṂHATI** is to design, implement, and rigorously verify an integrated AI-native Hospital Operating System that dissolves software boundaries while guaranteeing safety, privacy, and clinical foresight.

Specifically, the project delivers on eight core technical objectives:

1. **Unified Application Shell & Master Identity (Workstream A):**
   - Implement a unified single-page React application with role-based access control (Admin, Doctor, Nurse, Receptionist, Pharmacist, Lab Technician).
   - Establish a single canonical patient identifier (`ANVAYA-PID`) that persists seamlessly across outpatient registration, inpatient admissions, bed allocation, lab diagnostics, pharmacy orders, billing, and discharge.
2. **Clinical & Operational Command Center (Workstream A):**
   - Provide real-time operational visibility into hospital metrics: total, occupied, available, cleaning, and isolation beds; active admissions; pending diagnostic orders; and accounts receivable.
3. **Hospital Digital Twin Simulation Engine (Workstream B):**
   - Build a discrete-event simulation model using SimPy that simulates stochastic patient flow from Emergency to ICU and General Ward beds.
   - Accurately model downstream resource contention and boarding bottlenecks.
   - Implement a quantile Gradient Boosting Regressor to forecast 24-hour peak ICU demand with calibrated uncertainty intervals ($p_{10}, p_{50}, p_{90}$).
4. **Agentic Multi-Agent Orchestration (Workstream C):**
   - Implement a specialized 13-agent operational catalog (covering Triage, ICU Capacity, Bed Management, Discharge Planning, Lab Routing, Ambulance Dispatch, etc.).
   - Develop a goal-driven Directed Acyclic Graph (DAG) pipeline planner that decomposes operational hospital goals into executable steps.
   - Enforce mandatory human-in-the-loop approval gates for all consequential interventions (e.g. bed reallocation, critical medication orders).
5. **Central MLOps & Continuous Governance (Workstream D):**
   - Create a central model registry and unified inference gateway managing five clinical predictive models alongside the digital twin forecaster.
   - Implement automated Kolmogorov-Smirnov distribution drift detection.
   - Enforce McNemar's exact statistical hypothesis test ($p < 0.05$) to ensure candidate models statistically outperform production baselines before deployment.
6. **FHIR Interoperability & Cryptographic Consent (Workstream E):**
   - Deliver an HL7 FHIR R4 JSON facade generating compliant `Patient` and `Observation` resources mapped to LOINC coding standards.
   - Build an in-database SHA-256 cryptographic hash-chain ledger that immutably logs all consent grant and revocation actions, enabling one-click cryptographic integrity verification.
7. **Federated Learning Foundation (Workstream F):**
   - Implement an institutional Consortium Trust Node architecture (adapted from FLIP) that defines local differential privacy boundaries ($\epsilon = 1.25$, FedAvg + SecAgg+) to allow multi-hospital collaborative research without sharing raw patient data.
8. **Empirical Verification & Demonstration:**
   - Validate system reliability through automated unit testing, TypeScript production compilation, and an uninterrupted 20-step synthetic patient clinical journey.
