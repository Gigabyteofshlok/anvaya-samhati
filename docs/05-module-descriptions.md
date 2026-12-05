# ANVAYA SAṂHATI — Module Descriptions & Endpoint Catalog

This document details every major functional module within ANVAYA SAṂHATI, citing the exact backend router files in `app/api/v1/` and their corresponding frontend interfaces.

---

## 1. Authentication & Identity Management (`auth.py`, `users.py`)
- **Backend:** `app/api/v1/auth.py`, `app/api/v1/users.py`, `app/core/security.py`, `app/core/permissions.py`
- **Frontend:** `frontend/src/pages/LoginPage.tsx`
- **Capabilities:**
  - Standard OAuth2 password bearer token issuance (`POST /api/v1/auth/login`).
  - Stateless JWT token decode, expiry validation, and user context extraction (`get_current_user`).
  - 6 Granular roles: `ADMIN`, `DOCTOR`, `NURSE`, `RECEPTIONIST`, `PHARMACIST`, `LAB_TECHNICIAN`.
  - Endpoint-level permission dependencies: `require_permission("dashboard.view")`, `require_permission("patient.write")`.

---

## 2. Organization, Wards & Beds (`organization.py`, `beds.py`)
- **Backend:** `app/api/v1/organization.py`, `app/api/v1/beds.py`, `app/services/bed_state_machine.py`
- **Frontend:** `frontend/src/pages/BedManagementPage.tsx`
- **Capabilities:**
  - Multi-branch hierarchy: Hospital Organization → Branches → Clinical Wards → Beds.
  - 6-State Bed Finite State Automaton: `AVAILABLE`, `OCCUPIED`, `RESERVED`, `CLEANING`, `MAINTENANCE`, `ISOLATION`.
  - Prevents illegal transitions (e.g., an occupied bed cannot transition directly to available without passing through cleaning).

---

## 3. Patient Master Registry & Clinical Timeline (`patients.py`, `clinical.py`, `vitals.py`, `notes.py`)
- **Backend:** `app/api/v1/patients.py`, `app/api/v1/clinical.py`, `app/api/v1/vitals.py`, `app/api/v1/notes.py`
- **Frontend:** `frontend/src/pages/PatientsPage.tsx`, `frontend/src/pages/Patient360Page.tsx`
- **Capabilities:**
  - Centralized registration generating the canonical `ANVAYA-PID`.
  - Comprehensive demographics: name, gender, date of birth, emergency contact, blood group, allergies.
  - Unified Patient 360 view aggregating chronological events: admission, clinical observations, vitals trajectories, diagnostic reports, medications, and billing summaries.

---

## 4. Encounters, Appointments & Admissions (`encounters.py`, `appointments.py`, `admissions.py`)
- **Backend:** `app/api/v1/encounters.py`, `app/api/v1/appointments.py`, `app/api/v1/admissions.py`
- **Frontend:** `frontend/src/pages/AppointmentsPage.tsx`, `DoctorsPage.tsx`, `AdmissionsPage.tsx`
- **Capabilities:**
  - Doctor directory detailing department, OPD consultation fees, and working hours.
  - Slot scheduling with automatic collision detection to prevent double-booking.
  - Inpatient (IPD) admission workflows assigning attending physicians, admitting wards, and specific bed units.

---

## 5. Hospital Command Center (`dashboard.py`)
- **Backend:** `app/api/v1/dashboard.py`
- **Frontend:** `frontend/src/pages/CommandCenter.tsx`
- **Capabilities:**
  - Real-time aggregated hospital health: occupancy percentages, active admissions, today registrations/discharges.
  - Financial health indicators: total bills generated, payments collected, outstanding balance.
  - Diagnostic alerts: pending lab orders, critically low pharmacy stock items.
  - Auto-refreshes every 60 seconds with manual on-demand trigger.

---

## 6. Laboratory Diagnostics (`laboratory.py`)
- **Backend:** `app/api/v1/laboratory.py`, `app/models/phase5.py`
- **Frontend:** `frontend/src/pages/LaboratoryPage.tsx`
- **Capabilities:**
  - Multi-test catalog with standard reference ranges and units (CBC, ABG, LFT, KFT, Lipid Profile, Blood Glucose).
  - Four-stage diagnostic lifecycle: `LAB_ORDERED` → `SAMPLE_COLLECTED` → `PROCESSING` → `RESULT_READY` / `VERIFIED`.
  - Automatic clinical flagging for abnormal or panic-level values.

---

## 7. Pharmacy Inventory & Dispensing (`pharmacy.py`)
- **Backend:** `app/api/v1/pharmacy.py`, `app/models/phase5.py`
- **Frontend:** `frontend/src/pages/PharmacyPage.tsx`
- **Capabilities:**
  - Medication inventory tracking batch numbers, expiry dates, unit prices, and quantities on hand.
  - Physician e-prescribing with dosage, frequency, route, and duration instructions.
  - Pharmacist dispensing workflow with automatic inventory deduction and reorder threshold alerts.

---

## 8. Billing, Payments & Insurance (`billing.py`, `insurance.py`)
- **Backend:** `app/api/v1/billing.py`, `app/api/v1/insurance.py`, `app/models/phase5.py`, `phase6.py`
- **Frontend:** `frontend/src/pages/BillingPage.tsx`, `frontend/src/pages/InsurancePage.tsx`
- **Capabilities:**
  - Automated itemized charge consolidation: bed daily tariff, physician rounds, laboratory tests, medicines.
  - Multi-mode payment recording (Cash, Card, UPI, Bank Transfer) with receipt generation.
  - Insurance and Third-Party Administrator (TPA) claim tracking from submission through settlement.

---

## 9. Structured Multi-Disciplinary Discharge (`discharge.py`)
- **Backend:** `app/api/v1/discharge.py`
- **Frontend:** `frontend/src/pages/DischargePage.tsx`
- **Capabilities:**
  - Multi-stage clearance gates preventing premature patient release:
    1. Attending Physician Medical Signoff
    2. Nursing Bed & Equipment Clearance
    3. Pharmacy Medication Reconciliation
    4. Billing Account Settlement
  - Automatically triggers bed turnover state (`CLEANING`).

---

## 10. Hospital Digital Twin (`digital_twin.py`)
- **Backend:** `app/api/v1/digital_twin.py`, `app/services/digital_twin/simulation.py`, `forecaster.py`
- **Frontend:** `frontend/src/pages/DigitalTwinPage.tsx`
- **Capabilities:**
  - SimPy discrete-event simulation of ER, ICU, and General Ward patient flow.
  - Models downstream boarding bottlenecks.
  - Quantile Gradient Boosting Regressor forecasting 24-hr peak ICU bed demand with p10/p50/p90 intervals.

---

## 11. Agentic AI Orchestration (`agents.py`)
- **Backend:** `app/api/v1/agents.py`, `app/services/agents/registry.py`, `planner.py`
- **Frontend:** `frontend/src/pages/AgentCanvasPage.tsx`
- **Capabilities:**
  - 13 Specialized hospital agents (ER Triage, ICU Capacity, Bed Management, Discharge, etc.).
  - Natural-language goal to Directed Acyclic Graph (DAG) pipeline decomposition.
  - Strict human-in-the-loop approval gates for consequential operational actions.

---

## 12. Central MLOps Platform (`ml_ops.py`)
- **Backend:** `app/api/v1/ml_ops.py`, `app/ml/registry.py`, `inference_gateway.py`, `drift_detector.py`
- **Frontend:** `frontend/src/pages/MLOpsDashboardPage.tsx`
- **Capabilities:**
  - Unified inference gateway serving 5 clinical models (Sepsis, Mortality, Readmission, LOS, Bed Demand).
  - Kolmogorov-Smirnov distribution drift detection.
  - McNemar statistical validation test ($p < 0.05$) required before promoting candidate models.

---

## 13. FHIR Interoperability & Cryptographic Consent (`fhir_consent.py`)
- **Backend:** `app/api/v1/fhir_consent.py`, `app/services/fhir/facade.py`, `ledger.py`
- **Frontend:** `frontend/src/pages/ConsentManagementPage.tsx`
- **Capabilities:**
  - Native translation to HL7 FHIR R4 JSON schemas (`Patient`, `Observation`).
  - In-database SHA-256 cryptographic hash-chain ledger for patient consent grants and revocations.
  - Instant mathematical verification of ledger immutability and chain integrity.
