# ANVAYA SAṂHATI — System Requirements Specification

---

## 1. Hardware Requirements

### 1.1. Minimum Development & Demonstration Machine
- **Processor:** Intel Core i5 (8th Gen or later) / AMD Ryzen 5 3600 (4 physical cores, 8 threads minimum).
- **RAM:** 8 GB DDR4 (16 GB recommended for running backend, frontend, SimPy simulations, and IDE simultaneously).
- **Disk Storage:** 10 GB available SSD space for Node modules, Python Conda environment, model weights, and build artifacts.
- **Network Interface:** Stable broadband internet connection (required for SSL connection to Neon Serverless PostgreSQL).

### 1.2. Server Deployment Sizing (Target Production Prototype)
- **Application Server:** 2 vCPU, 4 GB RAM (Linux Ubuntu 22.04 LTS / Windows Server 2022).
- **Database Server:** 0.5–2.0 Compute Units (CU) on Neon Serverless PostgreSQL with auto-scaling.

---

## 2. Software Requirements

### 2.1. Backend Runtime Environment
- **Operating System:** Windows 10/11 or Ubuntu Linux 22.04 LTS.
- **Python Runtime:** Python 3.10.19 (installed via Miniconda/Anaconda under environment `blindspot`).
- **Web Framework:** FastAPI 0.110+ running on Uvicorn ASGI server.
- **ORM & Database Driver:** SQLAlchemy 2.0+, Psycopg2-binary 2.9.9.
- **Data Science & ML Libraries:**
  - `simpy` 4.1.2 (Discrete-event simulation)
  - `scikit-learn` 1.3+ (Predictive models & GBR forecaster)
  - `pandas` 2.2+ (Time-series sampling & dataframes)
  - `numpy` 1.26+ (Matrix computations)
  - `joblib` 1.3+ (Model artifact serialization)
  - `pydantic` 2.9+ / `pydantic-settings` 2.2+ (Schema validation & environment configuration)
- **Testing Framework:** `pytest` 8.3+ with `pytest-asyncio`.

### 2.2. Frontend Runtime Environment
- **Node.js:** v24.11.1+ (LTS).
- **Package Manager:** `npm` 11.6.2+.
- **Frontend Core:** React 19.0.0, TypeScript 5.5+.
- **Build Tool:** Vite 8.3.0.
- **Styling:** Tailwind CSS 4.0 with `@tailwindcss/vite` plugin.
- **State & Querying:**
  - `@tanstack/react-query` v5.0+ (Server state, caching, polling)
  - `zustand` v4.5+ (Client-side auth & session state)
  - `axios` v1.6+ (HTTP client with automatic JWT bearer interceptors)
  - `lucide-react` (Accessible UI iconography)
  - `recharts` / `@xyflow/react` (Charts & DAG node graph visualization)

### 2.3. Database & Cloud Services
- **Database Engine:** PostgreSQL 16 compatible.
- **Host:** Neon Serverless Cloud PostgreSQL (`ep-aged-sun-b7chuvh0-pooler.c-13.us-east-1.aws.neon.tech`).
- **Connection Mode:** SSL required (`sslmode=require&channel_binding=require`).

---

## 3. Network & Port Allocation

| Service | Protocol | Host / Binding | Port | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Backend API Server** | HTTP / REST | `127.0.0.1` | **8010** | FastAPI API gateway, Swagger docs (`/docs`) |
| **Frontend Dev Server** | HTTP | `localhost` | **5173** (or 5174)| Vite development server and HMR |
| **Vite Proxy Gateway** | HTTP Reverse Proxy| Internal | Forwards `/api/*` → `http://127.0.0.1:8010` |
| **Neon PostgreSQL** | PostgreSQL Wire | Cloud (AWS us-east-1)| **5432** | Remote relational database |
