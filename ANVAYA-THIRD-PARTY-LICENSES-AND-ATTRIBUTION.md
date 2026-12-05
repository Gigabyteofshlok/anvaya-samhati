# ANVAYA SAṂHATI — Third-Party Licenses and Attribution

**Document version:** 1.0  
**Audit date:** 2026-11-09  
**Prepared for:** ANVAYA SAṂHATI — Integrated AI Hospital Operating System  
**Main project root:** `B:\VS CODE\TY\EDAI`

---

> [!IMPORTANT]
> **Critical Legal Distinction:** ANVAYA did **not** copy source code from repositories that lack clear open-source licenses. For every such repository, ANVAYA independently implemented equivalent functionality from scratch, using only the *architectural concepts, domain logic patterns, and algorithmic ideas* observed during research. This document records that research lineage for full transparency.

---

## 1. Hospilot

| Field | Detail |
|-------|--------|
| **Repository Name** | Hospilot |
| **GitHub URL** | *(Private / internal — no public GitHub URL in README)* |
| **License Type** | ✅ **MIT License** |
| **Copyright Holder** | Copyright (c) 2026 Carer Healthcare AI |
| **License File** | `B:\VS CODE\TY\TRAIL FOR EDAI\ANVAYA-REFERENCE-REPOS\Hospilot\LICENSE` |
| **Attribution Requirements** | Retain copyright notice and permission notice in all copies or substantial portions of the software |
| **How Used in ANVAYA** | **Architectural concepts adapted.** The 13-agent hospital operational structure, Directed Acyclic Graph (DAG) planning pattern, and human-in-the-loop approval gate pattern were studied and independently re-implemented. ANVAYA's `registry.py` and `planner.py` are original ANVAYA code that embeds these patterns. |
| **Code Directly Copied** | None. All ANVAYA agent code is independently written. |
| **Risk Assessment** | 🟢 **Green — Permissive (MIT)** |

**MIT License Text (excerpt):**
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software…

---

## 2. FLIP (Federated Learning Interoperability Platform)

| Field | Detail |
|-------|--------|
| **Repository Name** | FLIP |
| **GitHub URL** | https://github.com/londonaicentre/FLIP |
| **License Type** | ✅ **Apache License 2.0** |
| **Copyright Holder** | Copyright (c) 2026 Guy's and St Thomas' NHS Foundation Trust & King's College London |
| **License File** | `B:\VS CODE\TY\TRAIL FOR EDAI\ANVAYA-REFERENCE-REPOS\FLIP\LICENSE.md` |
| **Attribution Requirements** | Retain copyright and attribution notices; include a copy of the Apache 2.0 license with any distribution of derivative works. NOTICE file contents must be reproduced if present. |
| **How Used in ANVAYA** | **Architectural concepts studied.** The Central Hub + Trust Node federated architecture pattern, the concept of data-stays-local federated training, and secure aggregation design were studied. ANVAYA implements a lightweight Trust Node stub (`app/services/federated/node.py`) inspired by this architecture. Neither PySyft nor any FLIP library code is installed or used in ANVAYA's production dependencies. |
| **Code Directly Copied** | None. |
| **Risk Assessment** | 🟢 **Green — Permissive (Apache 2.0)** |

**Apache 2.0 Key Terms:** Permissive for use, modification, and distribution; requires retention of copyright/attribution; does not grant trademark rights; includes patent retaliation clause.

---

## 3. medplum

| Field | Detail |
|-------|--------|
| **Repository Name** | medplum |
| **GitHub URL** | https://github.com/medplum/medplum *(inferred from standard Medplum project)* |
| **License Type** | ✅ **Apache License 2.0** |
| **Copyright Holder** | Medplum contributors (as stated in Apache 2.0 license file) |
| **License File** | `B:\VS CODE\TY\TRAIL FOR EDAI\ANVAYA-REFERENCE-REPOS\medplum\LICENSE.txt` |
| **Attribution Requirements** | Same as Apache 2.0 above: retain copyright/attribution notices; include license copy with distributions. |
| **How Used in ANVAYA** | **Standards reference only.** Medplum's codebase was used as the authoritative reference implementation to understand HL7 FHIR R4 resource schemas (Patient, Observation, Encounter). ANVAYA implemented a lightweight FHIR facade (`app/services/fhir/facade.py`) from scratch that conforms to the same public FHIR R4 standard. No Medplum server code, SDK, or dependencies are included in ANVAYA. |
| **Code Directly Copied** | None. FHIR R4 is an open HL7 standard; schemas are public specification, not Medplum IP. |
| **Risk Assessment** | 🟢 **Green — Permissive (Apache 2.0)** |

---

## 4. autonomous-ml

| Field | Detail |
|-------|--------|
| **Repository Name** | autonomous-ml |
| **GitHub URL** | https://github.com/ajitashwath/autonomous-ml |
| **License Type** | ⚠️ **No LICENSE File** |
| **Copyright Holder** | ajitashwath (GitHub user — portfolio/educational project) |
| **Attribution Requirements** | No formal open-source license exists. Under default copyright law, all rights reserved by the author. |
| **How Used in ANVAYA** | **Architectural concepts only — no code used.** The MLOps registry pattern (staging → production promotion), McNemar statistical gate concept (pairwise significance testing for model comparison), Evidently AI drift detection concept, and event-driven Airflow DAG trigger pattern were studied as domain research. ANVAYA independently implemented equivalent functionality in `app/ml/registry.py`, `app/ml/drift_detector.py`, and `app/ml/inference_gateway.py` using its own Python + PostgreSQL/SQLAlchemy/FastAPI stack. No Docker images, XGBoost training scripts, or any source files from this repository were copied. |
| **Code Directly Copied** | None. |
| **Risk Assessment** | 🟡 **Yellow — Concepts Only (No License — educational portfolio project)** |

> [!NOTE]
> Since autonomous-ml carries no open-source license, ANVAYA treated it as fully proprietary for code purposes. Only the publicly documented domain concepts (MLOps lifecycle patterns that are industry-standard) were used as inspiration.

---

## 5. ConsentMD

| Field | Detail |
|-------|--------|
| **Repository Name** | ConsentMD (ConsentMD_Prod) |
| **GitHub URL** | https://github.com/\<org\>/ConsentMD_Prod *(exact org not publicly stated in README)* |
| **License Type** | ⚠️ **No LICENSE File** |
| **Copyright Holder** | ConsentMD repository authors (undisclosed) |
| **Attribution Requirements** | No formal open-source license. Default copyright applies. |
| **How Used in ANVAYA** | **Consent lifecycle concept only — no code used.** The consent grant → revoke → audit lifecycle concept and the idea of tamper-evident consent records were studied as domain logic. ANVAYA replaced Hyperledger Fabric entirely with a SHA-256 Merkle hash chain implemented natively in Python + PostgreSQL (`app/services/consent/ledger.py`). No chaincode (JavaScript/Go), no Fabric SDK, no Caliper, and no React client code from ConsentMD were copied or adapted. The underlying consent domain model (grant/revoke/audit) is a well-established healthcare informatics pattern predating this repository. |
| **Code Directly Copied** | None. |
| **Risk Assessment** | 🟡 **Yellow — Concepts Only (No License — research/benchmark project)** |

---

## 6. Hospital-Digital-Twin

| Field | Detail |
|-------|--------|
| **Repository Name** | Hospital-Digital-Twin |
| **GitHub URL** | *(Not specified in README — submitted as academic exam work)* |
| **License Type** | ⚠️ **No LICENSE File** |
| **Copyright Holder** | Samir MAHAMAT SALEH, Ibrahima THIOYE, Darryl TOWA, Gil-Allen MOUNZEO, Divine Johyce BAGNENDA — "AI for Health" final exam project |
| **Attribution Requirements** | No formal open-source license. Academic work — full copyright retained by authors. |
| **How Used in ANVAYA** | **Simulation approach concepts only — no code used.** The SimPy discrete-event simulation approach for patient flow modeling (ER → ICU → ward with boarding cascades), the Gradient Boosting Regressor (GBR) concept for 24-hour ICU load forecasting, and the ECharts dashboard command-center visual pattern were studied as research. ANVAYA independently implemented its simulation engine (`app/services/digital_twin/simulation.py`) and ICU forecaster (`app/services/digital_twin/forecaster.py`) from scratch using SimPy, scikit-learn GradientBoostingRegressor, and NumPy — but writing all logic and feature engineering independently. |
| **Code Directly Copied** | None. SimPy, scikit-learn, and GBR are open-source libraries freely available independently of this project. |
| **Risk Assessment** | 🟡 **Yellow — Concepts Only (No License — academic final exam project, all code independently written)** |

> [!WARNING]
> This was an academic exam submission. ANVAYA exercised extra caution: no source files were referenced directly, only the high-level methodology described in the public README and the linked academic report were used as background research.

---

## 7. hospital-mgmt-system (SwasthayaSeva)

| Field | Detail |
|-------|--------|
| **Repository Name** | hospital-mgmt-system (SwasthayaSeva) |
| **GitHub URL** | *(Repository URL not explicitly stated in README; built by the Manus team)* |
| **License Type** | ⚠️ **Claimed MIT in README footer — but no LICENSE file present in repository** |
| **Copyright Holder** | Manus team (stated in README Contributors section) |
| **Attribution Requirements** | README states "MIT License — see LICENSE file for details" but no LICENSE file is present in the cloned repository. Attribution requirements of MIT would apply if the license claim is confirmed. |
| **How Used in ANVAYA** | **Clinical workflow structure studied — no code used.** The clinical module breakdown (lab management, pharmacy inventory, bed management, billing & invoicing, 6-role RBAC) served as a reference for hospital operational domain coverage. ANVAYA's equivalent modules were independently implemented using FastAPI/SQLAlchemy/PostgreSQL. The MySQL/tRPC/Drizzle ORM tech stack was not adopted. The 6-role RBAC structure inspired ANVAYA's expanded 15-role permission matrix (`app/core/permissions.py`), independently designed and implemented. |
| **Code Directly Copied** | None. |
| **Risk Assessment** | 🟡 **Yellow — Concepts Only (License claim in README not backed by LICENSE file; treated as no-license for code purposes)** |

---

## 8. vitalit-os

| Field | Detail |
|-------|--------|
| **Repository Name** | vitalit-os |
| **GitHub URL** | https://github.com/basedavishkar/vitalit-os |
| **License Type** | ✅ **MIT License** (confirmed by README badge linking to LICENSE) |
| **Copyright Holder** | basedavishkar (GitHub user) |
| **Attribution Requirements** | Retain copyright notice and MIT license text in copies or substantial portions of the software. |
| **How Used in ANVAYA** | **Frontend design system concepts adapted.** Dashboard layout patterns, stat/KPI card component structure, role-based sidebar design, and overall hospital admin UX patterns were studied and adapted into ANVAYA's React frontend design system. ANVAYA uses React + Vite + TypeScript; vitalit-os uses Next.js 14. No Supabase integration code was adopted (vitalit-os's backend dependency). ANVAYA uses PostgreSQL/Neon with FastAPI, not Supabase. |
| **Code Directly Copied** | None. Frontend components were independently written in ANVAYA's Vite/React environment. |
| **Risk Assessment** | 🟢 **Green — Permissive (MIT)** |

---

## Summary Table

| Repository | License | Risk | Code Copied | Usage Mode |
|------------|---------|------|-------------|------------|
| Hospilot | MIT | 🟢 Green | None | Architectural concepts → `agents/registry.py`, `planner.py` |
| FLIP | Apache 2.0 | 🟢 Green | None | Architecture concept → `federated/node.py` stub |
| medplum | Apache 2.0 | 🟢 Green | None | FHIR R4 schema reference → `fhir/facade.py` |
| autonomous-ml | No License | 🟡 Yellow | None | MLOps concepts → `app/ml/` |
| ConsentMD | No License | 🟡 Yellow | None | Consent lifecycle concept → `consent/ledger.py` |
| Hospital-Digital-Twin | No License (academic) | 🟡 Yellow | None | SimPy DES + GBR concept → `digital_twin/simulation.py`, `forecaster.py` |
| hospital-mgmt-system | No License (claimed MIT) | 🟡 Yellow | None | Clinical domain reference → `app/core/permissions.py` |
| vitalit-os | MIT | 🟢 Green | None | Dashboard UX patterns → React frontend design system |

---

## Apache 2.0 Compliance Notice

For repositories licensed under Apache 2.0 (FLIP, medplum), ANVAYA's use is for architectural research and standards reference. No Apache-licensed source files are distributed within ANVAYA. Should any Apache 2.0 licensed code ever be incorporated in a future distribution, the following compliance steps are required:

1. Include a copy of the Apache 2.0 license text
2. Retain all original copyright, patent, trademark, and attribution notices
3. Mark any modified files with prominent change notices
4. If a NOTICE file exists, reproduce its contents in the derivative work's documentation

---

*This document was prepared as part of the ANVAYA SAṂHATI project academic and research audit. All license texts were read from the actual files in the reference repository clones.*
