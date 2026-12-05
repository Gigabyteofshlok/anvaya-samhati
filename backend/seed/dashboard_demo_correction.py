"""Correct demographics in the existing synthetic dashboard cohort only."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select, text

from app.core.database import Base, SessionLocal
from app.core.hospital_time import hospital_zone
from app.models.audit import AuditLog
from app.models.patient import Patient
from seed.dashboard_demo import ALLOWLIST, BATCH, LABEL

CORRECTION = f"{BATCH}-registry-correction-v1"
FIELDS = ("first_name", "middle_name", "last_name", "mobile", "updated_at")
NAMES = """
Vedant Jagtap
Saanvi Bhide
Rehan Qureshi
Madhura Lele
Ishaan Pillai
Aditi Narvekar
Advait Menon
Nandini Rao
Dev Banerjee
Farah Siddiqui
Kunal Purohit
Pooja Raut
Naveen Shetty
Anushka Borkar
Sahil D'Souza
Tanvi Nair
Enya Dutta
Bhavna Sethi
Harsh Vora
Divya Chatterjee
Yash Wagh
Ritika Ahuja
Laksh Bhandari
Kriti Srivastava
Ojas Ranade
Mithila Iyer
Omkar Kolhe
Trisha Bansal
Vikram Chauhan
Suhani Mathur
Pranav Shinde
Ira Mukherjee
Rishabh Agarwal
Samar Mirza
Tejas Vaidya
Sakshi Kamat
Darshan Hegde
Zoya Khan
Indrajit Roy
Ipsita Das
Abhinav Basu
Kashvi Tiwari
Shrey Kulshreshtha
Reema Saxena
Neil Fernandes
Alisha Pereira
Jaspreet Sandhu
Simran Gill
Manav Choksi
Niyati Bhatt
Kartik Patwardhan
Udaya Ramachandran
Arvind Krishnan
Vaidehi Kelkar
Sameer Lakdawala
Riya Bohra
Aniket Rane
Rupal Mehta
Amol Gokhale
Samaira Rizvi
Siddharth Baruah
Tara Saikia
Raghav Dwivedi
Namita Tripathi
Chirag Shah
Sejal Trivedi
Soham Bhosale
Roshni Prabhu
Ritvik Kulkarni
Kalyani Joshi
""".strip().splitlines()


def encoded(value):
    return json.dumps(value, default=str, ensure_ascii=False, sort_keys=True)


def snapshot(db, table_name, predicate):
    table = Base.metadata.tables[table_name]
    return [dict(row) for row in db.execute(select(table).where(predicate).order_by(table.c.id)).mappings()]


def demographics(patient):
    values = {field: getattr(patient, field) for field in FIELDS}
    if values["updated_at"] is not None:
        values["updated_at"] = values["updated_at"].isoformat()
    return values


def audit_cohort(backup, expected_patients):
    patients = {p["id"]: p for p in backup["patients"]}
    encounters = {e["id"]: e for e in backup["encounters"]}
    beds = {b["id"]: b for b in backup["beds"]}
    discharges = {d["admission_id"]: d for d in backup["discharges"]}
    admissions = backup["admissions"]
    for e in encounters.values():
        patient = patients[e["patient_id"]]
        if e["branch_id"] != patient["registered_branch_id"] or e["started_at"] < patient["created_at"]:
            raise RuntimeError("Encounter precedes registration or references a different branch.")
        if e["ended_at"] and e["ended_at"] < e["started_at"]:
            raise RuntimeError("Encounter ends before it starts.")
    for a in admissions:
        p = patients[a["patient_id"]]
        e = encounters[a["encounter_id"]]
        b = beds.get(a["assigned_bed_id"])
        d = discharges.get(a["id"])
        if e["patient_id"] != p["id"] or e["branch_id"] != a["branch_id"] or a["admitted_at"] < e["started_at"]:
            raise RuntimeError("Admission has inconsistent clinical links.")
        if not b or b["branch_id"] != a["branch_id"]:
            raise RuntimeError("Admission bed assignment has an invalid branch or bed reference.")
        if a["status"] == "ACTIVE" and (
            a["discharged_at"] or d or b["status"] != "OCCUPIED" or b["current_admission_id"] != a["id"]
        ):
            raise RuntimeError("Active admission has an invalid bed or discharge state.")
        if a["status"] == "DISCHARGED" and (
            not d or not a["discharged_at"] or a["discharged_at"] <= a["admitted_at"]
            or d["patient_id"] != p["id"] or d["completed_at"] != a["discharged_at"]
        ):
            raise RuntimeError("Completed admission has an invalid discharge.")
    for event in backup["patient_events"]:
        if event["encounter_id"] is None or (event["metadata_json"] or {}).get("seed_batch") != BATCH:
            continue
        encounter = encounters[event["encounter_id"]]
        end = encounter["ended_at"]
        if (event["patient_id"] != encounter["patient_id"] or event["timestamp"] < encounter["started_at"]
                or (end and event["timestamp"] > end)):
            raise RuntimeError("A batch timeline event falls outside its linked encounter.")
    active = [a for a in admissions if a["status"] == "ACTIVE"]
    if len({a["assigned_bed_id"] for a in active}) != len(active):
        raise RuntimeError("An occupied bed has multiple active cohort admissions.")
    for p in patients.values():
        if not all(p[field] for field in ("first_name", "last_name", "mobile", "gender", "blood_group",
                                          "registered_branch_id", "created_at", "date_of_birth")):
            raise RuntimeError("Required demographics are missing.")
        if not 0 <= (p["created_at"].date() - p["date_of_birth"]).days <= 120 * 366:
            raise RuntimeError("A date of birth is inconsistent with registration.")
    if len(patients) != expected_patients:
        raise RuntimeError("Cohort membership drifted.")
    registration_dates = [p["created_at"].replace(tzinfo=timezone.utc).astimezone(hospital_zone()).date()
                          for p in patients.values()]
    return {
        "patients": len(patients), "encounters": len(encounters), "admissions": len(admissions),
        "discharges": len(discharges), "active": len(active),
        "without_admission": len(patients.keys() - {a["patient_id"] for a in admissions}),
        "conditions": len(backup["patient_conditions"]), "timeline_events": len(backup["patient_events"]),
        "diagnoses": len({r["condition_name"] for r in backup["patient_conditions"]}),
        "registration_range": [min(registration_dates).isoformat(), max(registration_dates).isoformat()],
    }


def run(db, operation, backup_path=None):
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(891267023)"))
    batch = db.query(AuditLog).filter_by(action="DASHBOARD_DEMO_SEEDED", entity_id=BATCH).one().new_state_json
    if db.query(AuditLog).filter_by(action="DASHBOARD_DEMO_ROLLED_BACK", entity_id=BATCH).first():
        raise RuntimeError("The original dashboard seed was rolled back.")
    expected = set(ALLOWLIST)
    ids = batch["records"]["patients"]
    patients = db.scalars(select(Patient).where(Patient.id.in_(ids)).order_by(Patient.patient_id).with_for_update()).all()
    if len(patients) != 70 or {p.patient_id for p in patients} != expected or set(batch["allowlist"]) != expected:
        raise RuntimeError("The live seed manifest and 70 authorized IDs do not match.")
    if any(not p.last_name.endswith(f" {LABEL}") for p in patients):
        raise RuntimeError("A manifest patient has lost the synthetic marker.")

    audit = db.query(AuditLog).filter_by(entity_id=CORRECTION).order_by(AuditLog.timestamp.desc()).first()
    applied = audit and audit.action == "DASHBOARD_DEMO_REGISTRY_CORRECTED"
    if operation == "rollback":
        if not applied:
            return {"correction": CORRECTION, "restored": 0}
        for p in patients:
            if demographics(p) != audit.new_state_json["rows"][p.id]:
                raise RuntimeError(f"{p.patient_id} changed after the correction. Rollback aborted.")
        for p in patients:
            values = dict(audit.old_state_json["rows"][p.id])
            if values["updated_at"]:
                values["updated_at"] = datetime.fromisoformat(values["updated_at"])
            table = Patient.__table__
            db.execute(table.update().where(table.c.id == p.id).values(**values))
        db.add(AuditLog(action="DASHBOARD_DEMO_REGISTRY_CORRECTION_ROLLED_BACK",
                        entity_type="SEED_BATCH_CORRECTION", entity_id=CORRECTION))
        return {"correction": CORRECTION, "restored": len(patients)}

    data = {}
    for name in ("patients", "encounters", "admissions", "discharges", "patient_events", "patient_conditions"):
        table = Base.metadata.tables[name]
        data[name] = snapshot(db, name, table.c.id.in_(ids) if name == "patients" else table.c.patient_id.in_(ids))
    data["beds"] = snapshot(db, "beds", Base.metadata.tables["beds"].c.id.in_(
        {a["assigned_bed_id"] for a in data["admissions"] if a["assigned_bed_id"]},
    ))
    summary = audit_cohort(data, 70)
    original_history = db.query(AuditLog).filter_by(
        action="SYNTHETIC_HISTORY_SEEDED", entity_id="longitudinal-demo-28-v1",
    ).one_or_none()
    protected = snapshot(db, "patients", ~Patient.__table__.c.id.in_(ids))
    protected_hash = hashlib.sha256(encoded(protected).encode()).hexdigest()
    clinical_hash = hashlib.sha256(encoded({k: v for k, v in data.items() if k != "patients"}).encode()).hexdigest()
    result = {"batch": BATCH, "correction": CORRECTION, **summary, "other_patients": len(protected),
              "prior_history_manifest_present": original_history is not None, "other_patient_sha256": protected_hash,
              "relationships_sha256": clinical_hash}
    if applied or operation == "verify":
        if not applied:
            return {**result, "applied": False}
        matches = all(demographics(p) == audit.new_state_json["rows"][p.id] for p in patients)
        if not matches:
            raise RuntimeError("Demographics differ from the applied correction manifest.")
        return {**result, "applied": True, "already_applied": True, "modified": 0,
                "other_patients_unchanged": protected_hash == audit.old_state_json["other_patient_sha256"],
                "relationships_unchanged": clinical_hash == audit.old_state_json["relationships_sha256"]}

    if backup_path is None or len(set(NAMES)) != 70:
        raise RuntimeError("The correction requires 70 unique names and a new local backup path.")
    with Path(backup_path).open("x", encoding="utf-8") as backup:
        backup.write(encoded({"batch": batch, "correction": CORRECTION, "records": data, "before": result}))
    before = {p.id: demographics(p) for p in patients}
    changed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    for i, (p, name) in enumerate(zip(patients, NAMES), 1):
        p.first_name, family = name.split(maxsplit=1)
        p.middle_name = None
        p.last_name = f"{family} {LABEL}"
        p.mobile = f"DEMO-TEL-{i:03d}"
        p.updated_at = changed_at
    db.flush()
    if db.query(Patient).filter(Patient.mobile.in_([p.mobile for p in patients]), ~Patient.id.in_(ids)).count():
        raise RuntimeError("A synthetic contact identifier conflicts with an existing patient.")
    db.add(AuditLog(
        action="DASHBOARD_DEMO_REGISTRY_CORRECTED", entity_type="SEED_BATCH_CORRECTION", entity_id=CORRECTION,
        old_state_json={**result, "rows": before}, new_state_json={"rows": {p.id: demographics(p) for p in patients}},
    ))
    return {**result, "applied": True, "modified": len(patients), "backup": str(backup_path)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("apply", "verify", "rollback"))
    parser.add_argument("--batch", required=True, choices=(BATCH,))
    parser.add_argument("--backup", type=Path)
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        url = db.get_bind().url
        if url.host not in {"localhost", "127.0.0.1", "::1"} or url.database != "anvaya_db":
            raise RuntimeError("This command is authorized only for local anvaya_db.")
        result = run(db, args.operation, args.backup)
    print(json.dumps(result, indent=2))
