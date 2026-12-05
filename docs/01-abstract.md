# ANVAYA SAṂHATI — Academic Abstract

**Title:** ANVAYA SAṂHATI: An Integrated, Multi-Agent AI-Native Hospital Operating System  
**Author:** Engineering Team  
**Institution / Project:** Final Year Engineering Capstone / Technical Demonstration  
**Keywords:** Hospital Operating System (HOS), Multi-Agent Systems, Discrete-Event Simulation, SimPy, MLOps, FHIR R4, Healthcare Interoperability, Cryptographic Consent

---

## Abstract

Modern healthcare delivery remains severely hindered by fragmented enterprise software ecosystems. Traditional hospital systems bifurcate administrative management, electronic health records (EHR), clinical diagnostic workflows, and machine learning models into disconnected software silos. This fragmentation creates severe operational bottlenecks, delays emergency patient care, risks clinical data privacy, and impedes the adoption of predictive artificial intelligence at the bedside.

To solve this challenge, we present **ANVAYA SAṂHATI**, a unified, multi-agent AI-native Hospital Operating System. Unlike conventional hospital information management systems, ANVAYA SAṂHATI synthesizes clinical administration, multi-agent automated orchestration, discrete-event simulation, continuous MLOps governance, and cryptographic interoperability into a single cohesive platform. The architecture is engineered as a modular monolith with service enclaves, built using Python (FastAPI), React 19 (TypeScript, Vite), and PostgreSQL (Neon Serverless Cloud).

The system integrates capabilities researched from eight state-of-the-art reference codebases:
1. **Core Hospital Workflows:** Conflict-free doctor scheduling, visual bed management with a 6-state finite automaton, and complete OPD/IPD admission-to-discharge clinical lifecycles.
2. **Hospital Digital Twin:** A discrete-event simulation engine powered by SimPy that models stochastic patient arrivals through Emergency, ICU, and General Ward beds, capturing real-world boarding bottlenecks and predicting 24-hour peak ICU load using quantile Gradient Boosting.
3. **Agentic AI Orchestration:** A 13-agent operational catalog adapted from the Hospilot paradigm, featuring a goal-to-pipeline Directed Acyclic Graph (DAG) planner and mandatory human-in-the-loop approval gates for high-stakes medical interventions.
4. **Central MLOps & Model Governance:** A unified inference gateway managing five clinical predictive models alongside continuous feature drift detection and automated McNemar statistical hypothesis gating ($p < 0.05$) to safely prevent model regression.
5. **Healthcare Interoperability & Cryptographic Trust:** An HL7 FHIR R4 JSON facade cross-mapped to a canonical patient identifier (`ANVAYA-PID`), paired with an in-database SHA-256 cryptographic hash-chain ledger that guarantees tamper-evident patient consent auditing.

Empirical verification of the platform demonstrates 100% test pass rates across 30 domain unit tests, clean production frontend compilation, sub-second API inference latency, and seamless continuous execution across a 20-step synthetic patient clinical journey. ANVAYA SAṂHATI demonstrates that unifying disparate clinical and operational silos under one intelligent operating system substantially elevates hospital operational efficiency, clinical foresight, and patient data integrity.
