"""Populate and verify the owner-authorized dashboard demonstration cohort."""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta
import json
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import inspect, select, text

import app.models  # noqa: F401
from app.core.database import Base, SessionLocal
from app.core.hospital_time import hospital_zone, utc_day_start, utc_naive
from app.models.admission import Admission
from app.models.audit import AuditLog
from app.models.bed import Bed
from app.models.clinical import PatientEvent
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.organization import Branch, Department
from app.models.patient import Patient, PatientCondition
from app.models.phase6 import Discharge

BATCH = "dashboard-demo-70-v1"
LABEL = "[SYNTHETIC DEMO]"
FIRST_NAMES = (
    "Aarav", "Ananya", "Vivaan", "Ishita", "Arjun", "Diya", "Kabir", "Meera",
    "Aditya", "Sneha", "Rohan", "Neha", "Nikhil", "Kavya",
)
SURNAMES = ("Deshmukh", "Patil", "Joshi", "Naik", "Sawant")
ALLOWLIST = tuple(f"DEMO-DB70-{i + 1:03d}" for i in range(70))
CONDITIONS = (
    "Viral febrile illness", "Dengue observation", "Malaria", "Community-acquired pneumonia",
    "COPD exacerbation", "Diabetes with hyperglycaemia", "Uncontrolled hypertension",
    "Chest pain observation", "Acute gastroenteritis", "Acute kidney injury",
    "Iron-deficiency anemia", "Closed wrist fracture", "Blunt trauma observation",
    "Acute appendicitis", "Post-operative recovery", "Urinary tract infection",
)


def bed_for(beds, intervals, start, end):
    return next((bed for bed in beds if all(
        upper <= start or end <= lower for lower, upper in intervals[bed.id]
    )), None)


def create_batch(db, now):
    branches = db.scalars(select(Branch).order_by(Branch.code)).all()
    doctors = db.scalars(select(User).filter_by(role="DOCTOR", is_active=True).order_by(User.id)).all()
    if not branches or not doctors or len(branches) > len(ALLOWLIST):
        raise RuntimeError("The batch requires configured branches and active treating doctors.")
    departments = defaultdict(list)
    for department in db.scalars(select(Department).order_by(Department.name, Department.id)):
        departments[department.branch_id].append(department)
    beds = defaultdict(list)
    for bed in db.scalars(select(Bed).filter_by(status="AVAILABLE", current_admission_id=None).order_by(Bed.id)):
        beds[bed.branch_id].append(bed)
    intervals = defaultdict(list)
    horizon = datetime.max
    for admission in db.scalars(select(Admission).where(Admission.assigned_bed_id.is_not(None))):
        if admission.status != "CANCELLED":
            intervals[admission.assigned_bed_id].append(
                (admission.admitted_at, admission.discharged_at or horizon)
            )
    records = defaultdict(list)
    occupied = {}
    today = now.astimezone(hospital_zone()).date()
    first_day = today - timedelta(days=6)
    cutoff = utc_naive(now)

    def add(model, code, **fields):
        table = model.__tablename__
        row_id = str(uuid5(NAMESPACE_URL, f"{BATCH}/{table}/{code}"))
        records[table].append(row_id)
        row = model(id=row_id, **fields)
        db.add(row)
        return row

    for i, code in enumerate(ALLOWLIST):
        day = first_day + timedelta(days=i // 10)
        midnight = utc_day_start(day)
        # Compress the final day's schedule into the elapsed part of the day.
        span = min(timedelta(days=1), cutoff - midnight)
        start = midnight + span * (.12 + .045 * (i % 10))
        end = start + span * .20
        if i // 10 < 6 and i % 5 == 2:
            end += timedelta(days=1)
            end = min(end, cutoff)
        wants_active = i // 10 == 6 and i % 10 >= 4
        branch = branches[i % len(branches)]
        pool = beds[branch.id]
        rotated = pool[i % len(pool):] + pool[:i % len(pool)] if pool else []
        bed = bed_for(rotated, intervals, start, horizon if wants_active else end)
        active = wants_active and bed is not None
        if bed is None:
            bed = bed_for(rotated, intervals, start, end)
        local_doctors = [doctor for doctor in doctors if doctor.branch_id == branch.id]
        staff = local_doctors or doctors
        doctor = staff[(i // len(branches)) % len(staff)]
        dept = departments[branch.id]
        department_id = dept[(i // len(branches)) % len(dept)].id if dept else None
        condition = CONDITIONS[i % len(CONDITIONS)]
        reason = f"{LABEL} {condition}"
        registered = start - timedelta(hours=2 + i % 31)
        patient = add(
            Patient, code, patient_id=code, first_name=FIRST_NAMES[i % len(FIRST_NAMES)],
            last_name=f"{SURNAMES[i // len(FIRST_NAMES)]} {LABEL}",
            date_of_birth=date(today.year - 19 - i % 65, 1 + i % 12, 1 + i % 27),
            gender=("MALE", "FEMALE")[i % 2] if i % 17 != 16 else "OTHER",
            blood_group=("A+", "B+", "O+", "AB+", "A-", "B-", "O-", "AB-")[i % 8],
            mobile=code, consent_status="PENDING", registered_branch_id=branch.id,
            created_at=registered, updated_at=registered,
        )
        db.flush()
        encounter = add(
            Encounter, code, patient_id=patient.id, branch_id=branch.id, department_id=department_id,
            attending_doctor_id=doctor.id, reason=reason, encounter_type="IPD" if bed else "OPD",
            status="ACTIVE" if active else "COMPLETED", started_at=start,
            ended_at=None if active else end, created_at=start, updated_at=start if active else end,
        )
        add(PatientCondition, code, patient_id=patient.id, condition_name=reason, onset_date=day,
            notes=f"{LABEL} {BATCH}", recorded_by=doctor.id, recorded_at=start)
        db.flush()
        if bed is None:
            continue
        intervals[bed.id].append((start, horizon if active else end))
        admission = add(
            Admission, code, admission_number=code, patient_id=patient.id, encounter_id=encounter.id,
            branch_id=branch.id, department_id=department_id, attending_doctor_id=doctor.id,
            admitted_by=doctor.id, assigned_bed_id=bed.id, reason=reason, diagnosis_notes=reason,
            admission_type=("OBSERVATION", "EMERGENCY", "ELECTIVE")[i % 3],
            status="ACTIVE" if active else "DISCHARGED", admitted_at=start,
            discharged_at=None if active else end, created_at=start, updated_at=start if active else end,
        )
        db.flush()
        if active:
            occupied[bed.id] = {"admission": admission.id, "updated_at": bed.updated_at.isoformat() if bed.updated_at else None}
            bed.status, bed.current_admission_id = "OCCUPIED", admission.id
        else:
            add(
                Discharge, code, patient_id=patient.id, admission_id=admission.id, status="DISCHARGED",
                attending_doctor_id=doctor.id, initiated_by_id=doctor.id, approved_by_id=doctor.id,
                discharge_reason=f"{LABEL} Observation completed", diagnosis_summary=reason,
                clinical_summary=f"{LABEL} Simulated hospital stay completed.",
                clinical_cleared=True, billing_cleared=True, insurance_cleared=True,
                pending_results_checked=True, initiated_at=end, completed_at=end,
            )
        events = [("PATIENT_ADMITTED", start)]
        if not active:
            events.append(("PATIENT_DISCHARGED", end))
        for kind, at in events:
            add(
                PatientEvent, f"{code}/{kind}", patient_id=patient.id, encounter_id=encounter.id,
                actor_id=doctor.id, event_type=kind, timestamp=at, title=f"{LABEL} {kind.replace('_', ' ').title()}",
                description=reason, source_module="SYNTHETIC_DEMO", metadata_json={"seed_batch": BATCH},
            )
    db.flush()
    return {"allowlist": list(ALLOWLIST), "records": dict(records), "occupied": occupied,
            "date_range": [first_day.isoformat(), today.isoformat()]}


def rollback_batch(db, data):
    records = data["records"]
    # Prevent new foreign-key references from racing the dependency check.
    for name, ids in records.items():
        table = Base.metadata.tables[name]
        db.execute(select(table.c.id).where(table.c.id.in_(ids)).with_for_update()).all()
    # Check every incoming single-column ID foreign key before deleting any batch rows.
    inspector = inspect(db.connection())
    for name in inspector.get_table_names():
        for fk in inspector.get_foreign_keys(name):
            target = fk["referred_table"]
            if target not in records or fk["referred_columns"] != ["id"]:
                continue
            preparer = db.get_bind().dialect.identifier_preparer
            table = preparer.quote(name)
            column = preparer.quote(fk["constrained_columns"][0])
            query = f"SELECT 1 FROM {table} WHERE {column} = ANY(:ids)"
            if name in records:
                query += " AND NOT (id = ANY(:owned))"
            if db.execute(text(query + " LIMIT 1"), {"ids": records[target], "owned": records.get(name, [])}).first():
                raise RuntimeError(f"Rollback blocked by a non-batch reference from {name} to {target}.")
    for bed_id, original in data["occupied"].items():
        bed = db.get(Bed, bed_id)
        if bed and bed.current_admission_id == original["admission"]:
            if bed.status != "OCCUPIED":
                raise RuntimeError("A batch bed changed state unexpectedly. Rollback aborted.")
            bed.status, bed.current_admission_id = "AVAILABLE", None
            bed.updated_at = datetime.fromisoformat(original["updated_at"]) if original["updated_at"] else None
    db.flush()
    for name in ("patient_events", "discharges", "admissions", "patient_conditions", "encounters", "patients"):
        table = Base.metadata.tables[name]
        db.execute(table.delete().where(table.c.id.in_(records.get(name, []))))


def verify(db, data):
    live = {}
    for name, ids in data["records"].items():
        table = Base.metadata.tables[name]
        live[name] = len(db.scalars(select(table.c.id).where(table.c.id.in_(ids))).all())
    if live != {name: len(ids) for name, ids in data["records"].items()}:
        raise RuntimeError("Some manifest records are missing.")
    totals = {}
    for branch in db.scalars(select(Branch).order_by(Branch.code)):
        patients = db.query(Patient).filter(
            Patient.id.in_(data["records"]["patients"]), Patient.registered_branch_id == branch.id,
        ).count()
        admissions = db.query(Admission).filter(
            Admission.id.in_(data["records"].get("admissions", [])), Admission.branch_id == branch.id,
        )
        statuses = defaultdict(int)
        for bed in db.scalars(select(Bed).filter_by(branch_id=branch.id)):
            statuses[bed.status] += 1
        totals[branch.code] = {
            "patients": patients, "admissions": admissions.count(),
            "discharged": admissions.filter_by(status="DISCHARGED").count(),
            "active": admissions.filter_by(status="ACTIVE").count(), "beds": dict(statuses),
        }
    return {"batch": BATCH, "date_range": data["date_range"], "persisted": live, "branches": totals}


def run(db, operation, now=None):
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(891267023)"))
    manifest = db.query(AuditLog).filter_by(action="DASHBOARD_DEMO_SEEDED", entity_id=BATCH).one_or_none()
    if db.query(AuditLog).filter_by(action="DASHBOARD_DEMO_ROLLED_BACK", entity_id=BATCH).first():
        return {"batch": BATCH, "rolled_back": True}
    if manifest and operation == "rollback":
        db.execute(text("LOCK TABLE beds, admissions IN SHARE ROW EXCLUSIVE MODE"))
        rollback_batch(db, manifest.new_state_json)
        db.add(AuditLog(action="DASHBOARD_DEMO_ROLLED_BACK", entity_type="SEED_BATCH", entity_id=BATCH))
        return {"batch": BATCH, "rolled_back": True}
    if manifest:
        return {**verify(db, manifest.new_state_json), "existing_batch": True}
    if operation != "seed":
        raise RuntimeError(f"No manifest exists for {BATCH}.")
    db.execute(text("LOCK TABLE beds, admissions IN SHARE ROW EXCLUSIVE MODE"))
    data = create_batch(db, now or datetime.now(hospital_zone()))
    db.add(AuditLog(action="DASHBOARD_DEMO_SEEDED", entity_type="SEED_BATCH", entity_id=BATCH, new_state_json=data))
    return verify(db, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("seed", "verify", "rollback"))
    parser.add_argument("--batch", required=True, choices=(BATCH,))
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        url = db.get_bind().url
        if url.host not in {"localhost", "127.0.0.1", "::1"} or url.database != "anvaya_db":
            raise RuntimeError("This command is authorized only for local anvaya_db.")
        result = run(db, args.operation)
    print(json.dumps(result, indent=2))
