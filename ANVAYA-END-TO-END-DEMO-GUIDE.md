# ANVAYA SAṂHATI — End-to-End Demonstration Guide

**Project:** ANVAYA SAṂHATI — AI-Powered Hospital Operating System  
**Document Version:** 1.0.0  
**Target:** Live Academic Evaluation & Technical Demonstration  
**Environment:** Backend on `http://127.0.0.1:8010`, Frontend on `http://localhost:5173` (or `5174`)

---

## 1. Quick Startup Instructions

### Terminal 1 — Backend (FastAPI)
```powershell
conda activate blindspot
cd "B:\VS CODE\TY\EDAI\backend"
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```
- API Docs: `http://127.0.0.1:8010/docs`
- Health check: `http://127.0.0.1:8010/api/health`

### Terminal 2 — Frontend (React Vite)
```powershell
cd "B:\VS CODE\TY\EDAI\frontend"
npm run dev
```
- Web Application: `http://localhost:5173` (or `http://localhost:5174`)

---

## 2. Synthetic Patient Persona for Demonstration

- **Full Name:** Aarav Vikram Sharma
- **Age / Gender:** 48 / Male
- **Chief Complaint:** Acute respiratory distress, persistent fever (38.9°C), suspected bacterial pneumonia
- **Synthetic Patient ID:** Generated automatically as `ANVAYA-PID-XXXXXX`
- **Assigned Doctor:** Dr. Rajesh Sharma (Pulmonology / Critical Care)
- **Assigned Ward/Bed:** Emergency ICU — Bed ICU-04

---

## 3. The 20-Step Continuous Clinical Journey

### Step 1: Login & Unified App Shell
1. Navigate to `http://localhost:5173/login`.
2. Login using administrative credentials (`admin@anvaya.demo` / password) or quick demo role picker.
3. Observe the unified sidebar with role-aware access controls.

### Step 2: Live Command Center
1. Navigate to `/command-center`.
2. Verify live metrics load: Total Beds, Occupied Beds, Available Beds, Registered Patients, Active Admissions, Today Discharges.
3. Confirm that the previous error ("Operational data could not be loaded") is resolved and live Neon PostgreSQL data is displayed.

### Step 3: Register Synthetic Patient
1. Navigate to `/patients`.
2. Click **Register Patient**.
3. Enter demographics: `Aarav Sharma`, DOB `1978-05-12`, Gender `Male`, Phone `+91 98765 43210`.
4. Click Save. Note the generated canonical `ANVAYA-PID`.

### Step 4: Book Doctor Appointment
1. Navigate to `/appointments`.
2. Click **New Appointment**.
3. Select Doctor: `Dr. Rajesh Sharma`, Patient: `Aarav Sharma`, Department: `Pulmonology`.
4. Set slot time. System automatically validates doctor schedule and confirms conflict-free booking.

### Step 5: Clinical Encounter Initiation
1. Navigate to `/doctor` or Reception desk.
2. Convert the scheduled appointment into an active clinical encounter.
3. Record initial presentation triage category (ESI Level 2 — Emergent).

### Step 6: Patient Admission
1. Navigate to `/admissions`.
2. Click **New Admission**. Select patient `Aarav Sharma`, Admission Type: `Emergency`, Attending Doctor: `Dr. Rajesh Sharma`.
3. Submit admission. An official admission number is generated.

### Step 7: Visual Bed Allocation
1. Navigate to `/beds`.
2. Observe the interactive ward bed grid.
3. Locate `Emergency Ward` or `ICU`, select available bed `ICU-04`.
4. Allocate bed to `Aarav Sharma`. Observe bed state transition from `Available` (Green) to `Occupied` (Red).

### Step 8: Vitals Recording & Clinical Notes
1. Open Patient 360 at `/patients/{id}`.
2. Record initial vitals: Heart Rate `118 bpm`, SpO2 `91%`, BP `135/88 mmHg`, Temp `102.1°F`, Respiratory Rate `26 /min`.
3. Add clinical note: *"Patient presenting with acute respiratory distress, bilateral crackles, tachycardia. Ordered urgent ABG, CBC, and Chest X-ray."*

### Step 9: Laboratory Order Creation
1. Navigate to `/laboratory`.
2. Click **Order Lab Test**.
3. Select Patient `Aarav Sharma`, Tests: `Complete Blood Count (CBC)` and `Arterial Blood Gas (ABG)`.
4. Order status enters `LAB_ORDERED`.

### Step 10: Specimen Collection
1. As Lab Technician / Nurse, locate the pending order.
2. Click **Collect Sample**. Enter specimen barcode. Status updates to `SAMPLE_COLLECTED`.

### Step 11: Enter Lab Results & Pathologist Verification
1. Click **Enter Results**: WBC `16,400 /µL` (High), PaO2 `62 mmHg` (Low), Lactate `2.4 mmol/L`.
2. Click **Verify & Finalize**. Results become immediately visible on Patient 360 timeline.

### Step 12: Pharmacy Prescription
1. Navigate to `/pharmacy`.
2. Click **New Prescription**.
3. Prescribe: `Ceftriaxone 1g IV BD`, `Azithromycin 500mg OD`, `Salbutamol Nebulization TDS`.
4. Submit prescription. System checks inventory stock levels automatically.

### Step 13: Medication Dispensing
1. In Pharmacy workspace, locate the pending prescription.
2. Allocate batches from inventory. Click **Dispense**.
3. System decrements `quantity_on_hand` and alerts if stock falls below reorder threshold.

### Step 14: Billing & Invoicing
1. Navigate to `/billing`.
2. Generate intermediate bill for `Aarav Sharma`.
3. System aggregates bed charges (ICU-04), laboratory fees (CBC, ABG), and dispensed pharmaceuticals.
4. Record partial payment (e.g. ₹15,000 via Cash/UPI). Outstanding balance updates automatically.

### Step 15: AI Predictive Intelligence
1. Navigate to `/mlops` or Patient 360 AI Risk panel.
2. Submit patient vitals to the Unified Inference Gateway (`/api/v1/ml/predict`).
3. Model evaluates:
   - Sepsis Risk: `HIGH (0.84 probability)`
   - Mortality Risk: `Moderate (0.28 probability)`
   - Expected Length-of-Stay: `5.2 days`
4. Notice the mandatory clinical decision-support disclaimer attached to every prediction.

### Step 16: Agentic AI Orchestration & Human Approval
1. Navigate to `/agent-canvas`.
2. Submit operational goal: *"Patient in ICU-04 developing severe ARDS. Prepare ventilator reserve and schedule infectious disease consultation."*
3. Hospilot DAG planner decomposes the goal into a multi-agent execution pipeline.
4. An approval gate triggers for high-stakes action: `RESERVE_VENTILATOR_BED`.
5. Clinician clicks **Approve** in the modal. Action is executed and recorded in the audit log.

### Step 17: Hospital Digital Twin Simulation
1. Navigate to `/digital-twin`.
2. Run SimPy discrete-event simulation: 5 days, 45 arrivals/day.
3. Observe real-time occupancy trajectories across ER, ICU, and General Ward beds.
4. Adjust what-if sliders: Increase arrivals to 90/day (Surge Scenario). Observe cascading ICU boarding backlogging into the ER.
5. Review the Gradient Boosting 24-hr Peak ICU load forecast with p10/p50/p90 uncertainty intervals.

### Step 18: FHIR Interoperability & Cryptographic Consent
1. Navigate to `/consent`.
2. For patient `Aarav Sharma`, toggle department disclosure consents:
   - Laboratory: `GRANTED`
   - Research / Clinical Trials: `REVOKED`
3. Click **Verify Ledger Integrity**. System traverses the in-database SHA-256 hash-chain and confirms `Chain Intact: VALID`.
4. Inspect FHIR R4 JSON representation via `/api/v1/fhir/Patient/{id}`, observing standard HL7 format.

### Step 19: Multi-Disciplinary Discharge
1. Once patient stabilizes, navigate to `/discharges`.
2. Initiate discharge request. Complete the clearance workflow:
   - Physician Medical Signoff: Approved
   - Nursing Bed Clearance: Complete
   - Pharmacy Reconciled: Complete
   - Billing Clearance: Balance Settled
3. Finalize discharge. Bed `ICU-04` transitions to `CLEANING` status.

### Step 20: Audit Verification & Command Center Reflection
1. Navigate to `/audit` to verify all actions (admission, vitals, lab order, consent, discharge) were logged immutably.
2. Return to `/command-center` and observe updated operational metrics: discharges today incremented, ICU bed released.

---

## 4. Summary

This 20-step demonstration proves that ANVAYA SAṂHATI functions as an integrated, multi-disciplinary hospital operating system where clinical care, operations, machine learning, and multi-agent AI work in harmony.
