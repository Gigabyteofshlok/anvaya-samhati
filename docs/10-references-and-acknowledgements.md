# ANVAYA SAṂHATI — References & Acknowledgements

---

## 1. References & Third-Party Codebases

The conceptual architecture of ANVAYA SAṂHATI was informed by the following open-source projects, research publications, and standards:

1. **Hospilot:**
   - *Title:* Hospilot: Autonomous Multi-Agent Operational Orchestrator for Healthcare
   - *Copyright:* (c) 2026 Carer Healthcare AI
   - *License:* MIT License
   - *Contribution to ANVAYA:* 13-agent operational taxonomy, DAG pipeline planner concepts, human-in-the-loop approval gate design.
2. **Hospital Digital Twin:**
   - *Authors:* Samir MAHAMAT SALEH, Ibrahima THIOYE, Darryl TOWA, Gil-Allen MOUNZEO, Divine Johyce BAGNENDA
   - *Context:* "AI for Health" Academic Exam Project
   - *Contribution to ANVAYA:* SimPy discrete-event queue modeling, ER-ICU boarding bottleneck dynamics, 24-hr peak ICU load forecasting using quantile Gradient Boosting.
3. **autonomous-ml:**
   - *Author:* Ajit Ashwath (`github.com/ajitashwath/autonomous-ml`)
   - *Contribution to ANVAYA:* MLOps central model registry design, feature drift score metrics, McNemar's statistical hypothesis gate for model promotion.
4. **medplum:**
   - *Project:* Medplum: Open Source Healthcare Platform & FHIR Server
   - *License:* Apache License 2.0
   - *Repository:* `github.com/medplum/medplum`
   - *Contribution to ANVAYA:* HL7 FHIR R4 JSON schema standards, LOINC vital sign coding structures.
5. **ConsentMD:**
   - *Project:* ConsentMD: Telemedicine Consent Platform on Hyperledger Fabric
   - *Contribution to ANVAYA:* Granular department-level consent lifecycle (grant/revoke) and cryptographic audit chain concepts.
6. **FLIP:**
   - *Institution:* London AI Centre / King's College London / Guy's and St Thomas' NHS Foundation Trust
   - *License:* Apache License 2.0
   - *Repository:* `github.com/London-AI-Centre/FLIP`
   - *Contribution to ANVAYA:* Privacy-preserving Trust Node architecture and consortium differential privacy boundaries ($\epsilon = 1.25$).
7. **vitalit-os:**
   - *Author:* Avishkar Patil (`github.com/basedavishkar/vitalit-os`)
   - *License:* MIT License
   - *Contribution to ANVAYA:* UI layout patterns, executive dashboard ergonomics, stat cards.
8. **hospital-mgmt-system (SwasthayaSeva):**
   - *Contribution to ANVAYA:* Healthcare role definitions (Admin, Doctor, Nurse, Receptionist, Pharmacist, Lab Tech), multi-stage bed state lifecycle.

---

## 2. Standards & Scientific Literature

1. **HL7 FHIR R4:** Health Level Seven International, *Fast Healthcare Interoperability Resources (FHIR) Release 4*, 2019. Available at: `https://hl7.org/fhir/R4/`.
2. **SimPy:** Team SimPy, *SimPy: Discrete event simulation for Python*, 2024. Available at: `https://simpy.readthedocs.io/`.
3. **McNemar Test in ML Evaluation:** Dietterich, T. G., *"Approximate Statistical Tests for Comparing Supervised Classification Learning Algorithms"*, Neural Computation, 10(7), 1895–1923, 1998.
4. **Emergency Severity Index (ESI):** Agency for Healthcare Research and Quality (AHRQ), *Emergency Severity Index (ESI): A Triage Tool for Emergency Department Care, Version 4*, 2020.
5. **Differential Privacy in Healthcare:** Dwork, C., & Roth, A., *"The Algorithmic Foundations of Differential Privacy"*, Foundations and Trends in Theoretical Computer Science, 9(3–4), 211–407, 2014.

---

## 3. Acknowledgements

We express our gratitude to the open-source healthcare and machine learning communities whose research, architectural designs, and benchmarks provided the technical foundation for ANVAYA SAṂHATI. All external architectural patterns were studied for academic purposes and independently implemented in accordance with ethical software engineering practices.
