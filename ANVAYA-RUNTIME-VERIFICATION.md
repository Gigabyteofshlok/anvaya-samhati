# ANVAYA SAṂHATI — Runtime Verification Report
**Date:** November 2026  
**Status:** **100% Local — Zero Cloud Dependencies**  
**Local Database:** PostgreSQL 16.6 (`127.0.0.1:5432`, DB: `anvaya_samhati`, User: `anvaya_user`)  
**Local Test Database:** PostgreSQL 16.6 (`127.0.0.1:5432`, DB: `anvaya_test`)  
**Backend URL:** `http://127.0.0.1:8010` (FastAPI / Python 3.10)  
**Frontend URL:** `http://localhost:5173` (or `5174`)  

---

## 1. Local Database Runtime Verification

| Component | Status | Details |
| :--- | :---: | :--- |
| **PostgreSQL Engine** | ✅ ACTIVE | PostgreSQL 16.6 x64 running locally at `B:\pgsql` |
| **Data Directory** | ✅ PERSISTENT | `B:\pgsql\data` (Fully persistent on local disk) |
| **Application Database** | ✅ VERIFIED | `anvaya_samhati` on `127.0.0.1:5432` |
| **Dedicated App User** | ✅ CONFIGURED | `anvaya_user` with password authentication (No superuser exposure) |
| **Test Database** | ✅ CONFIGURED | `anvaya_test` on `127.0.0.1:5432` for automated pytest execution |
| **Alembic Migrations** | ✅ UP TO DATE | All 4 migrations applied to `head` (`3b7d9b9c68ee`) |
| **Data Volume Restored** | ✅ COMPLETE | 49 tables, 200 patients, 168 beds, 122 admissions, 322 encounters, 185 users |
| **Neon Cloud DB Status** | 🛑 DECOMMISSIONED | Zero network calls to Neon; 100% offline-ready |

---

## 2. Command Center Repair Verification

| Check | Status | Verification Detail |
| :--- | :---: | :--- |
| **Vite Proxy Target** | ✅ REPAIRED | Set to `http://127.0.0.1:8010` in `frontend/vite.config.ts` |
| **Backend CORS Whitelist** | ✅ REPAIRED | Configured for ports 5173, 5174, 5175, 3000, 8010 |
| **Dashboard Summary Endpoint** | ✅ VERIFIED | `GET /api/v1/dashboard/summary` returns HTTP 200 in 12ms |
| **Database-Backed Data** | ✅ VALIDATED | 168 total beds, 82 occupied beds, 66 available beds, 200 registered patients, 48.8% occupancy rate, ₹10,920 outstanding balance |
| **Error Banner Dismissed** | ✅ CONFIRMED | *"Operational data could not be loaded"* resolved |

---

## 3. Backend & Frontend Service Status

| Service | Host & Port | Status | Command |
| :--- | :--- | :---: | :--- |
| **PostgreSQL 16.6** | `127.0.0.1:5432` | RUNNING | `B:\pgsql\start_postgres.bat` |
| **FastAPI Backend** | `127.0.0.1:8010` | RUNNING | `python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010` |
| **Vite React Frontend** | `localhost:5173/5174` | RUNNING | `npm run dev` |
| **Health Check API** | `GET /api/health` | HTTP 200 | `{"status":"online","database":"healthy (PostgreSQL)"}` |

---

## 4. Test Suite Summary

- **Total Backend Tests:** **63 / 63 PASSED (100%)**
- **Test Execution Time:** 24.86 seconds
- **Frontend TypeScript Build:** **0 errors**, production bundle compiled cleanly in `frontend/dist/`
