# ANVAYA SAṂHATI — AI & Machine Learning Methodology

This document outlines the predictive intelligence, discrete-event simulation, agentic orchestration, and MLOps governance methodologies implemented within ANVAYA SAṂHATI.

---

## 1. Clinical Predictive Models Overview

ANVAYA SAṂHATI hosts five trained clinical machine learning models alongside one operational forecasting model:

| Model ID | Clinical Domain | Model Family | Key Input Features | Output Target |
| :--- | :--- | :--- | :--- | :--- |
| `sepsis_risk` | Intensive Care / Emergency | Random Forest Classifier | Heart rate, WBC, Temperature, Respiratory Rate, Blood Pressure | Sepsis Probability & Risk Tier (`Low`, `Moderate`, `High`) |
| `mortality_risk` | Inpatient Care | Gradient Boosting Classifier | Age, Charlson Comorbidity, Creatinine, Platelet count, GCS | 30-Day In-Hospital Mortality Risk |
| `readmission` | Discharge Planning | Logistic Regression (L2) | Prior admissions, Length of stay, Diagnosis ICD-10, Polypharmacy | 30-Day Unplanned Readmission Risk |
| `length_of_stay`| Hospital Operations | Ridge Regressor | Admission acuity, Ward type, Age, Surgery scheduled | Expected Inpatient Days (Float) |
| `bed_demand` | Resource Planning | Multi-Layer Perceptron (MLP)| Day of week, Seasonality, Historical arrival rolling average | 24-hr Ward Bed Demand |
| `peak_icu_load` | Digital Twin Forecaster | Quantile Gradient Boosting | ER boarding count, Current ICU saturation, Severity index | Predicted Peak ICU Beds ($p_{10}, p_{50}, p_{90}$) |

All trained model weights and preprocessing encoders reside in `backend/ml/models/` and metadata in `backend/ml/metadata/`.

---

## 2. Hospital Digital Twin Simulation Methodology

Implemented in [`app/services/digital_twin/simulation.py`](file:///B:/VS%20CODE/TY/EDAI/backend/app/services/digital_twin/simulation.py):

### 2.1. Stochastic Process Modeling
1. **Patient Arrivals:** Modeled as a non-homogeneous Poisson process with inter-arrival times drawn from an exponential distribution:
   $$\Delta t \sim \text{Exponential}(\lambda(t))$$
   where $\lambda(t)$ represents the mean daily arrival rate adjusted by surge multipliers.
2. **Triage Severity (Emergency Severity Index - ESI 1 to 5):** Sampled from a categorical distribution representing clinical acuity ($P(\text{ESI}=1) = 0.05, P(\text{ESI}=2) = 0.20, \dots$).
3. **Queueing & Resource Contention:**
   - In SimPy, ER beds, ICU beds, and General Ward beds are defined as `simpy.Resource` objects.
   - High-acuity patients (ESI 1–2) require ICU beds following ER stabilization.
   - **Boarding Dynamics:** When the ICU resource is at 100% capacity, stabilized patients *board* in their ER stretchers, preventing incoming emergency patients from accessing those ER beds. This causes queue congestion to cascade backwards.

### 2.2. Peak ICU Demand Forecasting
Implemented in [`app/services/digital_twin/forecaster.py`](file:///B:/VS%20CODE/TY/EDAI/backend/app/services/digital_twin/forecaster.py):
- Uses Scikit-learn `GradientBoostingRegressor` with quantile loss functions ($\alpha = 0.10, 0.50, 0.90$):
  $$L_q(y, \hat{y}) = \max(q(y - \hat{y}), (1 - q)(\hat{y} - y))$$
- Evaluates operational features across a rolling 12-hour window: mean ER boarding time, ICU utilization gradient, and arrival velocity.
- Outputs calibrated prediction intervals: $[p_{10}, p_{90}]$, giving hospital administrators probabilistic boundaries for bed allocation.

---

## 3. Agentic Multi-Agent DAG Orchestration

Adapted from the Hospilot architectural framework and implemented in [`app/services/agents/planner.py`](file:///B:/VS%20CODE/TY/EDAI/backend/app/services/agents/planner.py):

### 3.1. The 13 Specialized Hospital Agents
1. `er_triage`: Triage scoring and trauma acuity evaluation.
2. `icu_capacity`: Intensive care bed and ventilator tracking.
3. `bed_management`: Ward transfers and bed turnover orchestration.
4. `discharge_planning`: Multi-disciplinary discharge expediting.
5. `ambulance_dispatch`: Fleet GPS and trauma team dispatch.
6. `pharmacy_stock`: Stock-out prevention and batch expiry tracking.
7. `billing_review`: Charge audits and insurance pre-authorization.
8. `staff_roster`: Nurse-to-patient ratio optimization.
9. `ot_scheduling`: Operation theatre turnaround scheduling.
10. `lab_routing`: Specimen routing and panic-value expediting.
11. `revenue_cycle`: Claims adjudication and payment collection.
12. `housekeeping`: Bed cleaning and infection control disinfection.
13. `appointment_coordination`: Outpatient slot booking and follow-up scheduling.

### 3.2. Directed Acyclic Graph (DAG) Pipeline Generation
When a clinician enters a natural-language operational goal, the planner:
1. Decomposes the intent into sub-tasks assigned to specific agents.
2. Synthesizes a DAG represented as `{ "nodes": [...], "edges": [...] }` compatible with the `@xyflow/react` visual canvas.
3. Classifies each task by risk tier:
   - **Low-Risk (Automated):** Querying bed availability, checking stock levels.
   - **High-Risk (Gated):** Reserving ICU beds, reallocating occupied beds, dispatching trauma teams, or ordering restricted medications.
4. Consequential actions generate a `PENDING_APPROVAL` gate requiring explicit clinician authorization before executing state transitions.

---

## 4. Continuous MLOps Governance & Statistical Gating

Adapted from `autonomous-ml` and implemented in [`app/ml/drift_detector.py`](file:///B:/VS%20CODE/TY/EDAI/backend/app/ml/drift_detector.py):

### 4.1. Feature Distribution Drift Monitoring
Tracks two-sample Kolmogorov-Smirnov (KS) test statistics comparing the baseline training distribution $F_0(x)$ against live inference batches $F_t(x)$:
$$D_{KS} = \sup_x |F_t(x) - F_0(x)|$$
If the $p$-value falls below 0.05, the feature is flagged as exhibiting distribution drift, triggering an alert on the MLOps Dashboard.

### 4.2. McNemar's Statistical Hypothesis Gate
To prevent deploying candidate models that merely exhibit random fluctuations in accuracy, candidate models must pass McNemar's test on paired prediction outcomes:
$$\chi^2 = \frac{(|b - c| - 1)^2}{b + c}$$
where:
- $b$ is the number of samples correctly predicted by the Candidate model but misclassified by the Production baseline.
- $c$ is the number of samples correctly predicted by Production but misclassified by the Candidate.

If $b > c$ and $p < 0.05$, the candidate is certified for deployment; otherwise, the gate fails closed, rejecting the candidate to safeguard patient care.
