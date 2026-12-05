# ANVAYA SAṂHATI — Limitations & Future Scope

---

## 1. Project Limitations (Academic Prototype Scope)

While ANVAYA SAṂHATI successfully demonstrates a unified Hospital Operating System, several intentional boundaries and technical trade-offs reflect its prototype nature:

1. **Database & CI Integration Test Friction:**
   - The application relies on **Neon Serverless PostgreSQL** via an active internet connection.
   - The original integration test harness (`tests/conftest.py`) assumes a local PostgreSQL instance running on `127.0.0.1:5432` to execute destructive schema migrations. Running those integration tests locally is blocked until a local PostgreSQL instance is installed.
2. **Federated Learning Network Deployment:**
   - Workstream F implements an on-premise institutional **Trust Node** (`app/services/federated/node.py`).
   - However, real cross-hospital federated training requires deploying independent nodes across distinct medical organizations with a Byzantine-tolerant secure parameter aggregator (e.g. PySyft or Flower). In this single-machine prototype, federated learning operates as an architectural stub.
3. **Cryptographic Consent Infrastructure:**
   - ConsentMD originally utilized Hyperledger Fabric with CouchDB state databases.
   - To avoid deploying an extensive enterprise blockchain network, ANVAYA implemented an in-database SHA-256 hash-chain ledger. While cryptographically tamper-evident, it relies on PostgreSQL table persistence rather than a distributed consensus protocol.
4. **Diagnostic Imaging (DICOM / PACS):**
   - The platform does not host a medical PACS server (such as Orthanc or dcm4chee) or a WebGL DICOM viewer (Cornerstone.js), restricting radiology workflows to textual reports.
5. **Hardware IoT Telemetry:**
   - Bedside ICU vitals and mechanical ventilator telemetry are submitted via REST API calls rather than direct serial/MQTT device drivers.

---

## 2. Future Scope & Roadmap

To transition ANVAYA SAṂHATI toward enterprise pilot deployment, the following technical enhancements are identified:

1. **Ayushman Bharat Digital Mission (ABDM) Milestone 1–3 Integration:**
   - Connect the FHIR R4 facade to India's National Health Authority (NHA) gateway.
   - Implement Ayushman Bharat Health Account (ABHA) address generation and Consent Manager gateway protocol.
2. **Real Multi-Hospital Federated Rounds:**
   - Deploy multiple ANVAYA instances across participating medical colleges.
   - Integrate the PySyft / Flower consortium coordinator to train cross-institutional oncology and sepsis models without sharing raw PHI.
3. **WebRTC Ambient Clinical Scribe:**
   - Implement an automated clinical documentation agent using Whisper AI to transcribe ambient physician-patient consultations directly into structured SOAP notes.
4. **PACS & 3D Volumetric Imaging:**
   - Integrate an Orthanc DICOM server with OHIF / Cornerstone.js to display CT, MRI, and X-ray studies directly within the Patient 360 timeline.
5. **Mobile Applications for Nursing & Bedside Care:**
   - Develop a React Native companion application for bedside barcode scanning of patient wristbands and medication unit doses (eMAR).
