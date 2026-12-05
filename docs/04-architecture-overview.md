# ANVAYA SAṂHATI — Complete Architecture Overview

---

## 1. Architectural Philosophy: The Modular Monolith

ANVAYA SAṂHATI rejects the premature complexity of microservice architectures for hospital operating systems. Distributed microservices introduce significant network latency, distributed transaction failures, complex eventual consistency bugs, and heavy DevOps overhead (Kubernetes, Kafka) that are counterproductive for an agile, academically verifiable clinical platform.

Instead, ANVAYA SAṂHATI is built as a **Modular Monolith with Specialized Service Enclaves**:
- A single, cohesive backend process running FastAPI.
- A single relational PostgreSQL database acting as the definitive source of truth.
- Clear internal module boundaries enforced through Python packaging and dependency injection.
- Isolated service enclaves for computation-heavy tasks (SimPy simulation, ML inference, cryptographic verification).
- A unified single-page React application acting as the clinical "single pane of glass."

---

## 2. End-to-End Architectural Flow

```mermaid
flowchart TD
    subgraph ClientTier ["Client Presentation Layer (React 19 + TypeScript)"]
        UI["Unified App Shell & Sidebar"]
        AuthCtx["Zustand Auth Store (JWT)"]
        QueryClient["TanStack React Query Cache"]
        
        UI -->|Route Selection| Pages["29 Clinical & Operations Pages\n(Command Center, Patient 360, Bed Grid,\nDigital Twin, Agent Canvas, MLOps, Consent)"]
        Pages --> QueryClient
        QueryClient --> Axios["Axios Interceptor (Bearer Token Injection)"]
    end

    subgraph NetworkTier ["Network & Reverse Proxy Layer"]
        Axios -->|HTTP /api/v1/*| ViteProxy["Vite Dev Server Proxy (Port 5173/5174)"]
        ViteProxy -->|Forward to Target| APIGateway["FastAPI HTTP Server (Port 8010)"]
    end

    subgraph BackendTier ["FastAPI Core Platform (Modular Monolith)"]
        APIGateway --> CORSMiddleware["CORS Middleware (Allowed Origins)"]
        CORSMiddleware --> SecurityMiddleware["JWT Authentication & RBAC Filter"]
        
        SecurityMiddleware --> MasterRouter["Master API Router (/api/v1)"]
        
        subgraph CoreDomains ["Core Hospital Domains"]
            MasterRouter --> AuthRouter["/auth, /users"]
            MasterRouter --> PatientRouter["/patients, /clinical, /vitals, /notes"]
            MasterRouter --> OpsRouter["/admissions, /beds, /appointments, /dashboard"]
            MasterRouter --> AncillaryRouter["/laboratory, /pharmacy, /billing, /insurance, /discharges"]
        end
        
        subgraph EnclaveDomains ["Intelligent Service Enclaves"]
            MasterRouter --> SimRouter["/simulation"]
            MasterRouter --> AgentRouter["/agents"]
            MasterRouter --> MLRouter["/ml"]
            MasterRouter --> FHIRRouter["/fhir, /consent"]
        end
        
        subgraph Services ["Service Implementation Engines"]
            SimRouter --> SimPyDES["SimPy Discrete-Event Queue Engine"]
            SimRouter --> GBRModel["Gradient Boosting 24hr ICU Forecaster"]
            AgentRouter --> DAGPlanner["Hospilot 13-Agent DAG Planner & Approvals"]
            MLRouter --> InfGW["Unified ML Inference Gateway (5 Models)"]
            MLRouter --> DriftEng["Evidently AI Drift & McNemar Gate"]
            FHIRRouter --> FHIRMapper["HL7 FHIR R4 JSON Facade"]
            FHIRRouter --> HashLedger["SHA-256 Cryptographic Consent Ledger"]
        end
    end

    subgraph PersistenceTier ["Database & Cloud Infrastructure"]
        CoreDomains --> SQLAlchemy["SQLAlchemy 2.0 ORM"]
        AncillaryRouter --> SQLAlchemy
        EnclaveDomains --> SQLAlchemy
        SQLAlchemy --> NeonCloud[("PostgreSQL 16 Database\n(Neon Cloud Serverless via SSL)")]
    end
```

---

## 3. Data Flow Across the Five Parallel Workstreams

1. **Workstream A (Core OS):** When a patient is registered, the backend generates an immutable `ANVAYA-PID`. This ID binds directly as a foreign key across admissions, beds, clinical encounters, diagnostic lab orders, pharmacy batches, and invoices.
2. **Workstream B (Digital Twin):** The SimPy simulation runs independently of live database transactions, executing parameterized what-if experiments. The GBR forecaster consumes recent bed occupancy rates to output forecasted saturation probabilities without mutating live clinical state.
3. **Workstream C (Agentic AI):** The Hospilot DAG planner parses clinician goals into structured multi-node pipelines. Read-only actions execute immediately; high-consequence actions generate a `PENDING_APPROVAL` gate that halts execution until an authorized clinician signs off.
4. **Workstream D (MLOps):** Clinical features flow into the inference gateway. The gateway queries registered model artifacts (`.joblib`), computes prediction probabilities, appends a mandatory clinical disclaimer, and logs features for drift monitoring.
5. **Workstream E (FHIR & Consent):** Any data request across departments checks the patient's active consent status. When granted or revoked, a new transaction block is linked to the previous SHA-256 block hash, maintaining a mathematically verifiable audit trail.
