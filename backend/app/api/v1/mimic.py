"""MIMIC-IV Clinical Database Demo 2.2 Research Integration API."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.identity import User
from app.models.mimic_research import (
    MimicAdmission,
    MimicDiagnosis,
    MimicIcuStay,
    MimicLabSummary,
    MimicPatient,
    MimicPrescription,
)
from app.services.mimic_service import import_mimic_demo

router = APIRouter(prefix="/mimic", tags=["MIMIC-IV Research Cohort"])


@router.get("/summary")
def get_mimic_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mimic.view")),
) -> Dict[str, Any]:
    patients = db.query(MimicPatient).count()
    admissions = db.query(MimicAdmission).count()
    icustays = db.query(MimicIcuStay).count()
    diagnoses = db.query(MimicDiagnosis).count()
    labs = db.query(MimicLabSummary).count()
    prescriptions = db.query(MimicPrescription).count()
    mortality = db.query(MimicAdmission).filter(MimicAdmission.hospital_expire_flag == 1).count()
    readmit_30d = db.query(MimicAdmission).filter(MimicAdmission.readmitted_30d == 1).count()

    return {
        "dataset": "MIMIC-IV Clinical Database Demo 2.2",
        "isolated_from_operational_patients": True,
        "counts": {
            "patients": patients,
            "admissions": admissions,
            "icustays": icustays,
            "diagnoses": diagnoses,
            "labs_sampled": labs,
            "prescriptions_sampled": prescriptions,
            "in_hospital_mortality": mortality,
            "readmitted_30d": readmit_30d,
        },
        "limitations": "De-identified 100-patient research subset without free-text clinical notes; not for clinical care.",
    }


@router.post("/import")
def trigger_mimic_import(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mimic.view")),
) -> Dict[str, Any]:
    try:
        return import_mimic_demo(db, actor_id=current_user.id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/patients")
def list_mimic_patients(
    limit: int = 25,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mimic.view")),
) -> List[Dict[str, Any]]:
    rows = db.query(MimicPatient).order_by(MimicPatient.subject_id).limit(limit).all()
    return [
        {
            "subject_id": r.subject_id,
            "gender": r.gender,
            "anchor_age": r.anchor_age,
            "anchor_year_group": r.anchor_year_group,
            "dod": r.dod,
        }
        for r in rows
    ]


@router.get("/patients/{subject_id}")
def get_mimic_patient_detail(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("mimic.view")),
) -> Dict[str, Any]:
    p = db.get(MimicPatient, subject_id)
    if not p:
        raise HTTPException(status_code=404, detail="MIMIC subject_id not found.")
    adms = db.query(MimicAdmission).filter(MimicAdmission.subject_id == subject_id).order_by(desc(MimicAdmission.admittime)).all()
    diags = db.query(MimicDiagnosis).filter(MimicDiagnosis.subject_id == subject_id).limit(30).all()
    labs = db.query(MimicLabSummary).filter(MimicLabSummary.subject_id == subject_id).limit(30).all()
    rxs = db.query(MimicPrescription).filter(MimicPrescription.subject_id == subject_id).limit(30).all()
    return {
        "patient": {"subject_id": p.subject_id, "gender": p.gender, "anchor_age": p.anchor_age, "dod": p.dod},
        "admissions": [
            {
                "hadm_id": a.hadm_id, "admission_type": a.admission_type, "los_days": a.los_days,
                "hospital_expire_flag": a.hospital_expire_flag, "readmitted_30d": a.readmitted_30d,
                "discharge_location": a.discharge_location,
            }
            for a in adms
        ],
        "diagnoses": [{"icd_code": d.icd_code, "icd_version": d.icd_version, "long_title": d.long_title} for d in diags],
        "labs": [{"label": l.label, "valuenum": l.valuenum, "valueuom": l.valueuom, "flag": l.flag} for l in labs],
        "prescriptions": [{"drug": rx.drug, "dose": f"{rx.dose_val_rx or ''} {rx.dose_unit_rx or ''}".strip(), "route": rx.route} for rx in rxs],
    }
