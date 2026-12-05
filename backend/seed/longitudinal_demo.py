"""Owner-authorized synthetic history for the 28-patient local demo cohort."""
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4, uuid5

from sqlalchemy import inspect, select, text

import app.models  # noqa: F401
from app.core.database import Base, SessionLocal
from app.models.admission import Admission
from app.models.audit import AuditLog
from app.models.clinical import ClinicalNote, FluidObservation, PatientEvent, PatientVital
from app.models.clinical_ai import ImagingStudy, MedicationAdministrationRecord
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.patient import Patient
from app.models.phase5 import LabOrder, LabResult, LabTestCatalog, Medicine, Prescription, PrescriptionItem
from app.models.phase6 import LabResultValue, LabTestComponent

BATCH = "longitudinal-demo-28-v1"
NAMESPACE = UUID("f008ba43-d2d6-4a32-a5f2-c59056a67021")
LABEL = "[SYNTHETIC DEMO]"
IST = timezone(timedelta(hours=5, minutes=30))


def utc_naive(value):
    return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value


def run(db, operation):
    url = db.get_bind().url
    if url.host not in {"localhost", "127.0.0.1", "::1"} or url.database != "anvaya_db":
        raise RuntimeError("This authorization applies only to local anvaya_db.")
    db.execute(text("SELECT pg_advisory_xact_lock(61479281)"))
    manifest = db.query(AuditLog).filter_by(action="SYNTHETIC_HISTORY_SEEDED", entity_id=BATCH).first()
    rolled_back = db.query(AuditLog).filter_by(action="SYNTHETIC_HISTORY_ROLLED_BACK", entity_id=BATCH).first()
    if operation == "rollback":
        if manifest and not rolled_back:
            for table_name, row_id in reversed(manifest.new_state_json["records"]):
                table = Base.metadata.tables[table_name]
                db.execute(table.delete().where(table.c.id == row_id))
            db.add(AuditLog(action="SYNTHETIC_HISTORY_ROLLED_BACK", entity_type="SEED_BATCH", entity_id=BATCH))
        return {"batch": BATCH, "rolled_back": bool(manifest)}
    if manifest:
        data = manifest.new_state_json
        return {**{key: value for key, value in data.items() if key not in {"records", "allowlist"}},
                "rolled_back": bool(rolled_back), "existing_batch": True}
    if operation == "verify":
        raise RuntimeError("Seed batch has not been executed.")

    patients = list(db.scalars(select(Patient).order_by(Patient.id).with_for_update()))
    admissions = list(db.scalars(select(Admission).filter_by(status="ACTIVE").with_for_update()))
    allowlist = {patient.id for patient in patients}
    if len(allowlist) != 28 or len(admissions) != 8 or any(a.patient_id not in allowlist for a in admissions):
        raise RuntimeError("Database population differs from the owner-authorized snapshot.")
    by_patient = {a.patient_id: a for a in admissions}
    if len(by_patient) != 8:
        raise RuntimeError("Active admissions must reference eight distinct demo patients.")
    now = datetime.now(IST)
    end = utc_naive(now).replace(second=0, microsecond=0)
    start = end - timedelta(days=7)
    records = []
    counts = Counter()
    per_patient = []

    def add(model, key, **fields):
        name = inspect(model).local_table.name
        row_id = str(uuid5(NAMESPACE, f"{BATCH}/{name}/{key}"))
        row = model(id=row_id, **fields)
        db.add(row)
        records.append((name, row_id))
        counts[name] += 1
        return row

    staff = {}
    for role in ("DOCTOR", "NURSE", "RADIOLOGIST", "LAB_TECHNICIAN"):
        staff[role] = add(User, role, username=f"history-demo-{role.lower()}",
                          email=f"history-demo-{role.lower()}@anvaya.demo", hashed_password="!",
                          full_name=f"{LABEL} {role.replace('_', ' ').title()}", role=role, is_active=False)
    doctor, nurse = staff["DOCTOR"], staff["NURSE"]
    catalog = add(LabTestCatalog, "cbc", code="DEMO-HISTORY-CBC", name=f"{LABEL} CBC",
                  category="HEMATOLOGY", specimen_type="Blood", is_active=False)
    medicine = add(Medicine, "dose", code="DEMO-HISTORY-DOSE", generic_name=f"{LABEL} Simulated oral study dose",
                   dosage_form="Demo tablet", is_active=False)
    db.flush()
    components = [
        (add(LabTestComponent, code, test_id=catalog.id, code=code, name=name, unit=unit,
             reference_low=low, reference_high=high), low, high, baseline)
        for code, name, unit, low, high, baseline in (
            ("HB", "Hemoglobin", "g/dL", 12, 17, 13.2),
            ("WBC", "Total WBC", "10^3/uL", 4, 11, 7.5),
            ("PLT", "Platelets", "10^3/uL", 150, 450, 215),
        )
    ]
    db.flush()
    for index, patient in enumerate(patients):
        admission = by_patient.get(patient.id)
        branch_id = admission.branch_id if admission else patient.registered_branch_id
        lower = max(start, utc_naive(admission.admitted_at)) if admission else start
        upper = min(end, utc_naive(admission.discharged_at)) if admission and admission.discharged_at else end
        if upper <= lower:
            raise RuntimeError("Admission has no valid interval within the requested history window.")
        scenario = ("respiratory observation", "post-procedure observation", "cardiovascular monitoring",
                    "febrile observation")[index % 4]
        if admission:
            encounter_id = admission.encounter_id
            encounter = db.get(Encounter, encounter_id)
            if not encounter or encounter.patient_id != patient.id:
                raise RuntimeError("Admission encounter does not match its patient.")
        else:
            encounter_id = add(Encounter, patient.id, patient_id=patient.id, branch_id=branch_id,
                               encounter_type="OPD", status="COMPLETED", started_at=lower, ended_at=upper,
                               attending_doctor_id=doctor.id, reason=f"{LABEL} Outpatient follow-up series").id
            db.flush()
        links = dict(patient_id=patient.id, encounter_id=encounter_id,
                     admission_id=admission.id if admission else None)
        duration = upper - lower
        def when(fraction):
            return lower + duration * fraction

        def event(key, kind, at, description, actor=doctor):
            add(PatientEvent, f"{patient.id}/{key}", patient_id=patient.id, encounter_id=encounter_id,
                actor_id=actor.id, event_type=kind, timestamp=at, title=f"{LABEL} {kind.replace('_', ' ').title()}",
                description=description, source_module="SYNTHETIC_DEMO", metadata_json={"seed_batch": BATCH})

        hours = duration.total_seconds() / 3600
        observations = max(2, int(hours / (1 if admission and index % 4 == 2 else 6 if admission else 12)))
        rx = add(Prescription, patient.id, **links, branch_id=branch_id, prescribed_by_id=doctor.id,
                 prescription_number=f"SD7-RX-{index:03}", status="PRESCRIBED",
                 notes=f"{LABEL} Simulated medication workflow", created_at=when(.02))
        db.flush()
        item = add(PrescriptionItem, patient.id, prescription_id=rx.id, medicine_id=medicine.id,
                   quantity=7, dosage="1 simulation unit", frequency="DAILY", duration_days=7)
        db.flush()
        event("assessment", "ASSESSMENT_DOCUMENTED", when(.02), f"Demonstration scenario: {scenario}.")
        event("rx", "PRESCRIPTION_CREATED", when(.02), "Simulated order recorded.")
        for slot in range(observations):
            at = when(.03 + .96 * slot / (observations - 1))
            swing = (slot * 7 + index) % 9
            add(PatientVital, f"{patient.id}/{slot}", **links, recorded_by=nurse.id, timestamp=at,
                heart_rate=72 + index % 9 + swing, bp_systolic=111 + swing * 2,
                bp_diastolic=68 + swing, spo2=94 + (slot + index) % 6 if index % 4 == 0 else 97 + swing % 3,
                respiratory_rate=16 + swing % 6, temperature=round(97.8 + swing * .13, 1),
                notes=f"{LABEL} {BATCH}")
        days = max(1, min(7, int(hours / 24 + .99)))
        for day in range(days):
            at = when((day + .5) / days)
            key = f"{patient.id}/{day}"
            status = ("ADMINISTERED", "ADMINISTERED", "HELD", "MISSED", "REFUSED")[(index + day) % 5]
            add(MedicationAdministrationRecord, key, **links, prescription_item_id=item.id,
                medicine_name=medicine.generic_name, dosage=item.dosage, route="ORAL",
                scheduled_time=at, administered_at=at if status == "ADMINISTERED" else None,
                administered_by_id=nurse.id if status == "ADMINISTERED" else None, recorded_by_id=nurse.id,
                status=status, notes=f"{LABEL} Simulated administration workflow", created_at=at)
            event(f"mar/{day}", "MEDICATION_ADMINISTRATION_RECORDED", at, f"Simulated dose status: {status}.", nurse)
            for role, actor, note_type in (("doctor", doctor, "PROGRESS_NOTE"), ("nurse", nurse, "NURSING_NOTE")):
                add(ClinicalNote, f"{key}/{role}", **links, author_id=actor.id, note_type=note_type,
                    title=f"{LABEL} {role.title()} observation {day + 1}",
                    content=f"Simulation day {day + 1}, {scenario}. Reviewed documented observations and the simulated dose status ({status.lower()}). Continue demonstration monitoring.",
                    created_at=at, updated_at=at)
                event(f"note/{day}/{role}", "CLINICAL_NOTE_CREATED", at, f"{role.title()} demonstration note recorded.", actor)
            if admission:
                add(FluidObservation, f"{key}/in", patient_id=patient.id, admission_id=admission.id,
                    recorded_by=nurse.id, direction="INTAKE", category="oral", volume_ml=1350 + (index + day) % 5 * 75,
                    observed_at=at.replace(tzinfo=timezone.utc))
                if (index + day) % 7:
                    add(FluidObservation, f"{key}/out", patient_id=patient.id, admission_id=admission.id,
                        recorded_by=nurse.id, direction="OUTPUT", category="urine", volume_ml=1000 + day * 65,
                        observed_at=at.replace(tzinfo=timezone.utc))
                event(f"fluid/{day}", "FLUID_OBSERVATION_RECORDED", at, "Demonstration fluid observations recorded.", nurse)
        for sample in range(3 if hours >= 48 else 2):
            at = when(.15 + .3 * sample)
            key = f"{patient.id}/{sample}"
            order = add(LabOrder, key, **links, branch_id=branch_id, test_id=catalog.id,
                        ordering_doctor_id=doctor.id, status="VERIFIED",
                        order_number=f"SD7-LAB-{index:03}-{sample}", clinical_notes=f"{LABEL} {scenario}",
                        sample_collected_at=at, created_at=at, updated_at=at)
            db.flush()
            lab = add(LabResult, key, order_id=order.id, result_value="See structured components",
                      entered_by_id=staff["LAB_TECHNICIAN"].id, verified_by_id=staff["LAB_TECHNICIAN"].id,
                      entered_at=at, verified_at=at, report_status="VERIFIED", comments=f"{LABEL} Demonstration results")
            db.flush()
            for component, low, high, baseline in components:
                value = round((125 + sample * 22 + index % 9) if component.code == "PLT" and index % 4 == 3
                              else baseline * (1 + .02 * ((index + sample) % 5 - 2)), 2)
                flag = "LOW" if value < low else "HIGH" if value > high else "NORMAL"
                add(LabResultValue, f"{key}/{component.code}", result_id=lab.id, component_id=component.id,
                    value_text=str(value), numeric_value=value, unit=component.unit,
                    reference_range=f"{low}–{high}", flag=flag, notes=f"{LABEL} {BATCH}")
                if flag != "NORMAL":
                    lab.flag = flag
            event(f"lab/{sample}", "LAB_RESULT_READY", at, "Demonstration CBC results available.")
        if index % 4 in (0, 1):
            at = when(.4)
            add(ImagingStudy, patient.id, **links, study_type="XRAY", body_region="Chest", ordered_by_id=doctor.id,
                clinical_indication=f"{LABEL} {scenario}", status="REPORTED", ai_analysis_status="NOT_SUPPORTED",
                study_metadata_json={"synthetic": True, "seed_batch": BATCH},
                report_draft=f"{LABEL} Report-only chest X-ray training scenario.",
                radiologist_review=f"{LABEL} Simulated review: no focal opacity described in this training scenario.",
                radiologist_id=staff["RADIOLOGIST"].id, reviewed_at=at, created_at=at, updated_at=at)
            event("imaging", "IMAGING_REPORT_AVAILABLE", at, "Synthetic report-only imaging case.")
        if admission:
            event("procedure", "PROCEDURE_DOCUMENTED", when(.35), "Simulated bedside pulse-oximetry spot check.", nurse)
        per_patient.append({"patient_id": patient.patient_id, "inpatient": bool(admission),
                            "vitals": observations, "doctor_notes": days, "nursing_notes": days})

    db.flush()
    report = {"batch": BATCH, "executed_at": now.isoformat(), "patients": len(allowlist),
              "active_admissions": len(admissions), "counts": dict(counts), "per_patient": per_patient}
    db.add(AuditLog(action="SYNTHETIC_HISTORY_SEEDED", entity_type="SEED_BATCH", entity_id=BATCH,
                    new_state_json={**report, "allowlist": sorted(allowlist), "records": records},
                    notes="Owner explicitly authorized the 28-patient local synthetic demo cohort."))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["seed", "verify", "rollback"])
    parser.add_argument("--batch", required=True, choices=[BATCH])
    args = parser.parse_args()
    with SessionLocal.begin() as session:
        report = run(session, args.operation)
    print(json.dumps(report, indent=2))
