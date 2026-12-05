"""Isolated MIMIC-IV Clinical Database Demo 2.2 ETL & Research Analytics Service."""
from __future__ import annotations

import csv
import gzip
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models.mimic_research import (
    MimicAdmission,
    MimicDiagnosis,
    MimicIcuStay,
    MimicImportBatch,
    MimicLabSummary,
    MimicPatient,
    MimicPrescription,
)

MIMIC_ROOT = (
    Path(__file__).resolve().parents[3]
    / "DATASETS"
    / "mimic-iv-clinical-database-demo-2.2"
    / "mimic-iv-clinical-database-demo-2.2"
)


def _read_gz_rows(sub: str, filename: str, limit: int | None = None):
    path = MIMIC_ROOT / sub / filename
    if not path.exists():
        raise FileNotFoundError(f"MIMIC-IV file not found: {path}")
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if limit is not None and i >= limit:
                break
            yield row


def import_mimic_demo(db: Session, actor_id: str | None = None) -> Dict[str, Any]:
    """Idempotently imports MIMIC-IV Demo 2.2 into isolated mimic_* tables."""
    existing_patients = db.query(MimicPatient).count()
    if existing_patients > 0:
        return {
            "status": "ALREADY_IMPORTED",
            "patients": existing_patients,
            "admissions": db.query(MimicAdmission).count(),
            "icustays": db.query(MimicIcuStay).count(),
            "diagnoses": db.query(MimicDiagnosis).count(),
            "labs": db.query(MimicLabSummary).count(),
            "prescriptions": db.query(MimicPrescription).count(),
        }

    batch = MimicImportBatch(
        dataset_version="mimic-iv-clinical-database-demo-2.2",
        imported_by_id=actor_id,
        status="RUNNING",
    )
    db.add(batch)
    db.flush()

    p_count = 0
    for r in _read_gz_rows("hosp", "patients.csv.gz"):
        db.add(MimicPatient(
            subject_id=int(r["subject_id"]),
            gender=r["gender"],
            anchor_age=int(r["anchor_age"]),
            anchor_year=int(r["anchor_year"]),
            anchor_year_group=r.get("anchor_year_group"),
            dod=r.get("dod") or None,
            import_batch_id=batch.id,
        ))
        p_count += 1
    db.flush()

    # Pre-index admissions per subject to compute 30-day readmission flag
    adm_rows = list(_read_gz_rows("hosp", "admissions.csv.gz"))
    by_subj: Dict[int, list] = {}
    for r in adm_rows:
        by_subj.setdefault(int(r["subject_id"]), []).append(r)
    readmit_set = set()
    for sid, rows in by_subj.items():
        rows.sort(key=lambda x: x["admittime"])
        for i in range(len(rows) - 1):
            try:
                d1 = datetime.fromisoformat(rows[i]["dischtime"])
                a2 = datetime.fromisoformat(rows[i + 1]["admittime"])
                if (a2 - d1).total_seconds() / 86400.0 <= 30.0:
                    readmit_set.add(int(rows[i]["hadm_id"]))
            except Exception:
                pass

    a_count = 0
    for r in adm_rows:
        hadm_id = int(r["hadm_id"])
        los_days = None
        try:
            if r.get("admittime") and r.get("dischtime"):
                los_days = round(
                    (datetime.fromisoformat(r["dischtime"]) - datetime.fromisoformat(r["admittime"])).total_seconds() / 86400.0,
                    2,
                )
        except Exception:
            pass
        db.add(MimicAdmission(
            hadm_id=hadm_id,
            subject_id=int(r["subject_id"]),
            admittime=r["admittime"],
            dischtime=r.get("dischtime") or None,
            deathtime=r.get("deathtime") or None,
            admission_type=r.get("admission_type"),
            admission_location=r.get("admission_location"),
            discharge_location=r.get("discharge_location"),
            insurance=r.get("insurance"),
            language=r.get("language"),
            marital_status=r.get("marital_status"),
            race=r.get("race"),
            hospital_expire_flag=int(r.get("hospital_expire_flag") or 0),
            los_days=los_days,
            readmitted_30d=1 if hadm_id in readmit_set else 0,
        ))
        a_count += 1
    db.flush()

    icu_count = 0
    for r in _read_gz_rows("icu", "icustays.csv.gz"):
        db.add(MimicIcuStay(
            stay_id=int(r["stay_id"]),
            subject_id=int(r["subject_id"]),
            hadm_id=int(r["hadm_id"]),
            first_careunit=r.get("first_careunit"),
            last_careunit=r.get("last_careunit"),
            intime=r.get("intime"),
            outtime=r.get("outtime"),
            los=float(r["los"]) if r.get("los") else None,
        ))
        icu_count += 1

    diag_lookup = {
        (r["icd_code"], r["icd_version"]): r["long_title"]
        for r in _read_gz_rows("hosp", "d_icd_diagnoses.csv.gz")
    }
    d_count = 0
    for r in _read_gz_rows("hosp", "diagnoses_icd.csv.gz"):
        db.add(MimicDiagnosis(
            subject_id=int(r["subject_id"]),
            hadm_id=int(r["hadm_id"]),
            seq_num=int(r["seq_num"]),
            icd_code=r["icd_code"],
            icd_version=int(r["icd_version"]),
            long_title=diag_lookup.get((r["icd_code"], r["icd_version"])),
        ))
        d_count += 1

    lab_lookup = {
        r["itemid"]: r
        for r in _read_gz_rows("hosp", "d_labitems.csv.gz")
    }
    l_count = 0
    for r in _read_gz_rows("hosp", "labevents.csv.gz", limit=5000):
        item = lab_lookup.get(r["itemid"], {})
        db.add(MimicLabSummary(
            labevent_id=int(r["labevent_id"]),
            subject_id=int(r["subject_id"]),
            hadm_id=int(r["hadm_id"]) if r.get("hadm_id") else None,
            itemid=int(r["itemid"]),
            label=item.get("label"),
            fluid=item.get("fluid"),
            category=item.get("category"),
            charttime=r.get("charttime"),
            valuenum=float(r["valuenum"]) if r.get("valuenum") else None,
            valueuom=r.get("valueuom") or None,
            ref_range_lower=float(r["ref_range_lower"]) if r.get("ref_range_lower") else None,
            ref_range_upper=float(r["ref_range_upper"]) if r.get("ref_range_upper") else None,
            flag=r.get("flag") or None,
        ))
        l_count += 1

    rx_count = 0
    for r in _read_gz_rows("hosp", "prescriptions.csv.gz", limit=3000):
        db.add(MimicPrescription(
            subject_id=int(r["subject_id"]),
            hadm_id=int(r["hadm_id"]),
            drug=r.get("drug") or "Unknown",
            drug_type=r.get("drug_type"),
            dose_val_rx=r.get("dose_val_rx"),
            dose_unit_rx=r.get("dose_unit_rx"),
            route=r.get("route"),
            starttime=r.get("starttime"),
            stoptime=r.get("stoptime"),
        ))
        rx_count += 1

    batch.patients_imported = p_count
    batch.admissions_imported = a_count
    batch.icustays_imported = icu_count
    batch.diagnoses_imported = d_count
    batch.labs_imported = l_count
    batch.prescriptions_imported = rx_count
    batch.status = "COMPLETED"
    batch.notes = "Imported into isolated mimic_* research tables; operational ANVAYA patients untouched."
    db.commit()

    return {
        "status": "COMPLETED",
        "batch_id": batch.id,
        "patients": p_count,
        "admissions": a_count,
        "icustays": icu_count,
        "diagnoses": d_count,
        "labs": l_count,
        "prescriptions": rx_count,
    }
