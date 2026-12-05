"""Enrich six existing synthetic admissions without posting unapproved charges."""
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import text

from app.core.database import SessionLocal
from app.models.admission import Admission, BedAllocation
from app.models.audit import AuditLog
from app.models.bed import Bed
from app.models.clinical import ClinicalNote, PatientEvent, PatientVital
from app.models.clinical_ai import ClinicalAlert, MedicationAdministrationRecord
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.organization import Ward
from app.models.patient import Patient, PatientAllergy, PatientMedication
from app.models.phase5 import LabOrder, LabResult, LabTestCatalog, Medicine, Prescription, PrescriptionItem
from app.services.billing_service import begin_allocation, end_allocation

BATCH = "doctor-queue-demo-six-v1"
LABEL = "[SYNTHETIC DEMO]"
CASES = (
    ("065", "LOW", "Viral febrile illness", "Two days of fever, myalgia and sore throat; now tolerating oral fluids.",
     "No chronic diagnosis reported in the simulated history.", "Adhesive tape", "Contact itching",
     (86, 116, 74, 99.3, 17, 98), "White blood cell count", "5.8", "10^3/uL", "NORMAL",
     "Paracetamol", "ORAL", "Monitor temperature and oral intake; review persistent fever."),
    ("066", "LOW", "Dengue observation", "Four days of fever with headache and retro-orbital pain; no simulated bleeding.",
     "Prior uncomplicated febrile illness.", "Ibuprofen", "Hives",
     (92, 108, 70, 100.1, 19, 99), "Platelet count", "112", "10^3/uL", "LOW",
     "Oral rehydration salts", "ORAL", "Trend platelets and reassess hydration and bleeding symptoms."),
    ("067", "LOW", "Malaria", "Three days of intermittent chills and fever after travel; alert and drinking.",
     "Prior iron deficiency documented in the simulated history.", "Trimethoprim-sulfamethoxazole", "Rash",
     (98, 112, 68, 101.2, 20, 97), "Peripheral film", "P. vivax forms observed", None, "ABNORMAL",
     "Antimalarial plan", "ORAL", "Review smear with the treating team and track fever and intake."),
    ("068", "CRITICAL", "Severe community-acquired pneumonia", "Five days of productive cough and fever; worsening breathlessness since yesterday.",
     "Remote admission for respiratory infection; no documented chronic oxygen use.", "Penicillin", "Hives",
     (126, 94, 58, 102.4, 33, 85), "Venous lactate", "3.4", "mmol/L", "HIGH",
     "Antimicrobial review", "IV", "ICU-level observation scenario. Escalation and simulated antimicrobial plan require clinician review."),
    ("069", "HIGH", "COPD exacerbation", "Three days of increased dyspnoea and sputum with baseline activity limitation.",
     "Prior COPD exacerbation and maintenance inhaler use.", "Latex", "Contact rash",
     (109, 134, 80, 99.0, 27, 89), "Arterial carbon dioxide pressure", "56", "mmHg", "HIGH",
     "Maintenance inhaler", "INHALATION", "Trend respiratory effort, oxygen saturation and repeat blood gas if reviewed."),
    ("070", "HIGH", "Diabetes with hyperglycaemia", "Two days of thirst, polyuria and fatigue after interruption of usual medication.",
     "Type 2 diabetes and a history of irregular follow-up.", "Metformin", "Gastrointestinal intolerance",
     (103, 124, 76, 98.7, 22, 98), "Plasma glucose", "346", "mg/dL", "HIGH",
     "Glucose management plan", "SC", "Review serial glucose and fluid balance; reconcile the medication plan."),
)


def run(db):
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(891267023)"))
    previous = db.query(AuditLog).filter_by(action="DOCTOR_QUEUE_DEMO_SEEDED", entity_id=BATCH).one_or_none()
    if previous:
        return {**previous.new_state_json["summary"], "existing_batch": True}
    source = db.query(AuditLog).filter_by(action="DASHBOARD_DEMO_SEEDED", entity_id="dashboard-demo-70-v1").one()
    allowed = set(source.new_state_json["records"]["patients"])
    original_beds = source.new_state_json["occupied"]
    db.execute(text("LOCK TABLE beds, admissions IN SHARE ROW EXCLUSIVE MODE"))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    records = {}
    counts = Counter()
    occupied = None

    def add(model, key, **values):
        name = model.__tablename__
        row = model(id=str(uuid5(NAMESPACE_URL, f"{BATCH}/{name}/{key}")), **values)
        db.add(row)
        db.flush()
        counts[name] += 1
        records.setdefault(name, []).append(row.id)
        return row

    actor = add(User, "actor", username="queue-demo-recorder", email="queue-demo-recorder@anvaya.demo",
                hashed_password="!", full_name=f"{LABEL} Queue training recorder", role="DOCTOR", is_active=False)
    for suffix, severity, diagnosis, complaint, history, allergy, reaction, vitals, test, value, unit, flag, medication, route, monitoring in CASES:
        code = f"DEMO-DB70-{suffix}"
        patient = db.query(Patient).filter_by(patient_id=code).one()
        if patient.id not in allowed or not patient.last_name.endswith(LABEL):
            raise RuntimeError(f"Unverified synthetic record {code}.")
        admission = db.query(Admission).filter_by(patient_id=patient.id, status="ACTIVE").one()
        encounter = db.get(Encounter, admission.encounter_id)
        bed = db.get(Bed, admission.assigned_bed_id)
        if (encounter.patient_id != patient.id or encounter.branch_id != admission.branch_id or not bed
                or bed.branch_id != admission.branch_id or bed.status != "OCCUPIED" or bed.current_admission_id != admission.id):
            raise RuntimeError(f"Inconsistent current admission links for {code}.")
        links = {"patient_id": patient.id, "admission_id": admission.id, "encounter_id": encounter.id}
        if not db.query(BedAllocation.id).filter_by(admission_id=admission.id).first():
            if original_beds.get(bed.id, {}).get("admission") != admission.id:
                raise RuntimeError(f"Initial bed placement cannot be established for {code}.")
            moved = db.query(PatientEvent.id).filter_by(encounter_id=encounter.id, event_type="BED_TRANSFERRED").first()
            if moved:
                raise RuntimeError(f"Documented transfers require reconciliation for {code}.")
            begin_allocation(db, admission, bed, admission.admitted_at)
            db.flush()
        if severity == "CRITICAL" and bed.ward.ward_type != "ICU":
            intensive = db.query(Bed).join(Ward, Bed.ward_id == Ward.id).filter(
                Bed.branch_id == admission.branch_id, Ward.ward_type == "ICU",
                Bed.status == "AVAILABLE", Bed.current_admission_id.is_(None),
                ~db.query(Admission.id).filter(Admission.assigned_bed_id == Bed.id, Admission.status == "ACTIVE").exists(),
            ).order_by(Bed.bed_number, Bed.id).first()
            if intensive:
                end_allocation(db, admission, now)
                db.flush()
                records["icu_transfer"] = {"from_bed": bed.id, "to_bed": intensive.id, "admission_id": admission.id}
                bed.status, bed.current_admission_id = "CLEANING", None
                intensive.status, intensive.current_admission_id = "OCCUPIED", admission.id
                admission.assigned_bed_id = intensive.id
                begin_allocation(db, admission, intensive, now)
                occupied = intensive.bed_number
                add(PatientEvent, f"{suffix}/bed", patient_id=patient.id, encounter_id=encounter.id,
                    actor_id=actor.id, event_type="BED_TRANSFERRED", timestamp=now, title=f"{LABEL} ICU bed transfer",
                    source_module="SYNTHETIC_DEMO", metadata_json={"seed_batch": BATCH, **records["icu_transfer"]})
        add(PatientAllergy, suffix, patient_id=patient.id, allergen=allergy, reaction=f"{LABEL} {reaction}",
            severity="MODERATE", status="ACTIVE", recorded_at=now, recorded_by=actor.id)
        add(PatientMedication, suffix, patient_id=patient.id, medication_name=f"{LABEL} {medication}",
            dose="Historical entry or draft; no active order", route=route, frequency="SEE_CLINICAL_NOTE",
            status="INACTIVE", recorded_by=actor.id)
        note = add(ClinicalNote, suffix, **links, author_id=actor.id, note_type="PROGRESS_NOTE",
                   title=f"{LABEL} {diagnosis} | clinician review pending",
                   content=f"{LABEL}\nChief complaint and course: {complaint}\nHistory: {history}\nAssessment: {diagnosis}.\nMonitoring: {monitoring}\nTraining records only. No treatment or clinician approval recorded.",
                   created_at=now, updated_at=now)
        pulse, systolic, diastolic, temperature, respiratory, spo2 = vitals
        for index, minutes in enumerate((40, 15, 0)):
            at = max(admission.admitted_at, now - timedelta(minutes=minutes))
            change = (2 - index) * (1 + int(suffix) % 3)
            add(PatientVital, f"{suffix}/{index}", **links, recorded_by=actor.id, timestamp=at, created_at=at,
                heart_rate=pulse + change, bp_systolic=systolic - change, bp_diastolic=diastolic,
                temperature=temperature, respiratory_rate=respiratory, spo2=max(81, spo2 - change / 2),
                notes=f"{LABEL} Simulated observation for {diagnosis}.")
        catalog = add(LabTestCatalog, suffix, code=f"DQ-LAB-{suffix}", name=f"{LABEL} {test}",
                      specimen_type="Blood", category="TRAINING", price=0, is_active=False)
        order = add(LabOrder, suffix, **links, branch_id=admission.branch_id, test_id=catalog.id,
                    order_number=f"DQ-LAB-{suffix}", ordering_doctor_id=actor.id, status="COMPLETED",
                    clinical_notes=f"{LABEL} Simulated result; clinician review pending.", sample_collected_at=now,
                    created_at=now, updated_at=now)
        add(LabResult, suffix, order_id=order.id, result_value=value, unit=unit, flag=flag,
            entered_at=now, entered_by_id=actor.id, report_status="RESULT_READY",
            comments=f"{LABEL} Simulated measurement only. No verification signature.")
        med = add(Medicine, suffix, code=f"DQ-RX-{suffix}", generic_name=f"{LABEL} {medication}",
                  dosage_form="Training reference", is_active=False)
        prescription = add(Prescription, suffix, **links, branch_id=admission.branch_id,
                           prescribed_by_id=actor.id, prescription_number=f"DQ-RX-{suffix}",
                           notes=f"{LABEL} Draft for review; dispensing prohibited.", status="DRAFT", created_at=now)
        item = add(PrescriptionItem, suffix, prescription_id=prescription.id, medicine_id=med.id,
                   quantity=1, dosage="Not authorized", status="PENDING")
        add(MedicationAdministrationRecord, suffix, **links, prescription_item_id=item.id, medicine_name=med.generic_name,
            route=route, scheduled_time=now, created_at=now, status="HELD", recorded_by_id=actor.id,
            notes=f"{LABEL} Training hold; no administration occurred.")
        add(ClinicalAlert, suffix, patient_id=patient.id, admission_id=admission.id,
            alert_type="SYNTHETIC_MONITORING", severity=severity, source_module="SYNTHETIC_DEMO", source_entity_id=note.id,
            title=f"{LABEL} {diagnosis} monitoring", message=monitoring, created_at=now)
        for kind, title in (("CLINICAL_NOTE_CREATED", "Assessment recorded"),
                            ("LAB_RESULT_READY", f"{test} result recorded"),
                            ("MONITORING_REVIEW_PENDING", "Monitoring review pending")):
            add(PatientEvent, f"{suffix}/{kind}", patient_id=patient.id, encounter_id=encounter.id,
                actor_id=actor.id, event_type=kind, title=f"{LABEL} {title}", timestamp=now,
                source_module="SYNTHETIC_DEMO", metadata_json={"seed_batch": BATCH})
    summary = {"batch": BATCH, "patients": 6, "icu_bed": occupied, "counts": dict(counts)}
    db.add(AuditLog(action="DOCTOR_QUEUE_DEMO_SEEDED", entity_type="SEED_BATCH", entity_id=BATCH,
                    notes=LABEL, new_state_json={"summary": summary, "records": records}))
    return summary


if __name__ == "__main__":
    with SessionLocal.begin() as session:
        url = session.get_bind().url
        if url.host not in {"localhost", "127.0.0.1", "::1"} or url.database != "anvaya_db":
            raise RuntimeError("This command is authorized only for local anvaya_db.")
        result = run(session)
    print(json.dumps(result, indent=2))
