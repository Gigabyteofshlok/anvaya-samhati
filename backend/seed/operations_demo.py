"""Append the authorized operations cohort, draft tariffs and training inventory."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text

from app.core.database import SessionLocal
from app.core.hospital_time import hospital_zone, utc_day_start, utc_naive
from app.models.admission import Admission
from app.models.audit import AuditLog
from app.models.bed import Bed
from app.models.clinical import PatientEvent
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.organization import Branch
from app.models.patient import Patient, PatientCondition
from app.models.phase5 import BillingTariff, InventoryBatch, Medicine, StockMovement
from app.models.phase6 import Discharge
from app.services.billing_service import ROOM_TARIFFS, begin_allocation, end_allocation
from seed.dashboard_demo import LABEL, bed_for

BATCH = "anvaya-operations-demo-10-v1"
PEOPLE = (
    ("Amrita", "Mundhe", "FEMALE", "Community-acquired pneumonia"),
    ("Vivek", "Kohli", "MALE", "Dengue observation"),
    ("Pallavi", "Thampi", "FEMALE", "Post-operative monitoring"),
    ("Nishant", "Shirodkar", "MALE", "Acute gastroenteritis"),
    ("Anjali", "Nanda", "FEMALE", "Diabetes with hyperglycaemia"),
    ("Mihir", "Gandhi", "MALE", "Closed ankle fracture"),
    ("Saba", "Ansari", "FEMALE", "Iron-deficiency anaemia"),
    ("Sudhir", "Balakrishnan", "MALE", "Hypertension follow-up"),
    ("Anupama", "Soren", "FEMALE", "Migraine follow-up"),
    ("Devansh", "Kashyap", "MALE", "Allergic rhinitis"),
)

# Form, unit, category, prescription classification, then real product presentations.
CATALOG = (
    ("Tablet", "tablet", "Analgesic", True, "Paracetamol|500 mg;Ibuprofen|200 mg;Naproxen|250 mg;Diclofenac|50 mg;Mefenamic acid|250 mg;Aspirin|325 mg;Etoricoxib|60 mg;Celecoxib|100 mg"),
    ("Tablet", "tablet", "Cardiovascular", True, "Amlodipine|5 mg;Losartan|50 mg;Telmisartan|40 mg;Ramipril|2.5 mg;Enalapril|5 mg;Bisoprolol|5 mg;Atenolol|25 mg;Metoprolol tartrate|25 mg;Hydrochlorothiazide|25 mg;Indapamide|1.5 mg;Spironolactone|25 mg;Furosemide|40 mg;Atorvastatin|10 mg;Rosuvastatin|10 mg;Clopidogrel|75 mg"),
    ("Tablet", "tablet", "Diabetes", True, "Metformin|500 mg;Gliclazide|40 mg;Glimepiride|1 mg;Sitagliptin|100 mg;Vildagliptin|50 mg;Linagliptin|5 mg;Dapagliflozin|10 mg;Empagliflozin|10 mg;Pioglitazone|15 mg;Acarbose|50 mg"),
    ("Tablet", "tablet", "Antibiotic", True, "Azithromycin|500 mg;Clarithromycin|250 mg;Cefuroxime axetil|250 mg;Cefixime|200 mg;Ciprofloxacin|500 mg;Levofloxacin|500 mg;Metronidazole|400 mg;Linezolid|600 mg;Amoxicillin/clavulanate|500/125 mg"),
    ("Capsule", "capsule", "Antibiotic", True, "Amoxicillin|500 mg;Cephalexin|500 mg;Clindamycin|150 mg;Doxycycline|100 mg;Nitrofurantoin|100 mg;Cefadroxil|500 mg"),
    ("Capsule", "capsule", "Gastrointestinal", True, "Omeprazole|20 mg;Esomeprazole|20 mg;Lansoprazole|30 mg;Loperamide|2 mg;Ursodeoxycholic acid|300 mg;Pancrelipase|10,000 lipase units"),
    ("Tablet", "tablet", "Supportive care", True, "Pantoprazole|40 mg;Famotidine|20 mg;Ondansetron|4 mg;Metoclopramide|10 mg;Cetirizine|10 mg;Loratadine|10 mg;Montelukast|10 mg;Folic acid|5 mg;Levothyroxine|50 mcg;Prednisolone|5 mg;Calcium carbonate|500 mg;Ferrous sulfate|200 mg"),
    ("Syrup", "bottle", "Oral liquid", True, "Lactulose|3.35 g/5 mL;Ambroxol|15 mg/5 mL;Guaifenesin|100 mg/5 mL;Chlorpheniramine|2 mg/5 mL"),
    ("Suspension", "bottle", "Oral liquid", True, "Paracetamol oral suspension|120 mg/5 mL;Ibuprofen oral suspension|100 mg/5 mL;Azithromycin oral suspension|200 mg/5 mL;Amoxicillin oral suspension|125 mg/5 mL;Sucralfate suspension|1 g/10 mL;Aluminium hydroxide/magnesium hydroxide|200/200 mg per 5 mL"),
    ("Injection", "vial or ampoule", "Emergency or inpatient", True, "Ceftriaxone|1 g;Cefotaxime|1 g;Meropenem|500 mg;Piperacillin/tazobactam|4/0.5 g;Gentamicin|40 mg/mL;Amikacin|250 mg/mL;Hydrocortisone sodium succinate|100 mg;Dexamethasone sodium phosphate|4 mg/mL;Adrenaline|1 mg/mL;Atropine|0.6 mg/mL;Noradrenaline|1 mg/mL;Dopamine|40 mg/mL;Ondansetron injection|2 mg/mL;Pantoprazole injection|40 mg;Phytomenadione|10 mg/mL"),
    ("IV infusion", "bag", "Infusion", True, "Normal saline|0.9%, 500 mL;Dextrose|5%, 500 mL;Ringer lactate|500 mL;Dextrose-normal saline|5%/0.9%, 500 mL;Mannitol|20%, 100 mL"),
    ("Topical", "tube or bottle", "Topical care", False, "Calamine lotion|100 mL;Clotrimazole cream|1%;Zinc oxide ointment|20%;Povidone-iodine solution|10%;Petrolatum ointment|30 g"),
    ("Consumable", "unit", "Medical supplies", False, "Sterile gauze swab|10 × 10 cm;Elastic crepe bandage|10 cm;Sterile IV cannula|20 G;Sterile syringe|5 mL;IV infusion set|20 drops/mL;Examination gloves|Medium;Surgical mask|Three-layer;Wound dressing|10 × 12 cm;Specimen container|60 mL;Alcohol prep swab|Single use"),
)


def run(db, now=None):
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    db.execute(text("SELECT pg_advisory_xact_lock(891267023)"))
    prior = db.query(AuditLog).filter_by(action="OPERATIONS_DEMO_SEEDED", entity_id=BATCH).one_or_none()
    if prior:
        return {**prior.new_state_json["summary"], "existing_batch": True}
    db.execute(text("LOCK TABLE beds, admissions IN SHARE ROW EXCLUSIVE MODE"))
    now = now or datetime.now(hospital_zone())
    at = utc_naive(now)
    today = now.astimezone(hospital_zone()).date()
    branches = db.scalars(select(Branch).filter_by(is_active=True).order_by(Branch.code)).all()
    actor = db.scalars(select(User).filter_by(role="SUPER_ADMIN", is_active=True).order_by(User.id)).first()
    doctors = db.scalars(select(User).filter_by(role="DOCTOR", is_active=True).order_by(User.id)).all()
    if not branches or not actor:
        raise RuntimeError("An active branch and administrator are required.")
    registry = defaultdict(list)

    def add(model, key, **fields):
        table = model.__tablename__
        row = model(id=str(uuid5(NAMESPACE_URL, f"{BATCH}/{table}/{key}")), **fields)
        db.add(row)
        db.flush()
        registry[table].append(row.id)
        return row

    missing_doctors = max(0, 5 - sum(doctor.branch_id in {b.id for b in branches} for doctor in doctors))
    for i in range(missing_doctors):
        doctors.append(add(User, str(i), username=f"ops-demo-clinic-{i+1}", email=f"ops-demo-clinic-{i+1}@anvaya.demo",
                           full_name=f"{LABEL} {('Dr. Rujuta Soman', 'Dr. Ashwin Nambiar', 'Dr. Trisha Anand', 'Dr. Hasan Ali', 'Dr. Tapan Das')[i]}",
                           role="DOCTOR", hashed_password="!", branch_id=branches[i % len(branches)].id,
                           specialization=("Family Medicine", "Internal Medicine", "General Surgery")[i % 3]))
    if not doctors:
        raise RuntimeError("No doctor is available to link the demo cohort.")
    occupancy = defaultdict(list)
    for admission in db.scalars(select(Admission).where(Admission.assigned_bed_id.is_not(None), Admission.status != "CANCELLED")):
        occupancy[admission.assigned_bed_id].append((admission.admitted_at, admission.discharged_at or datetime.max))
    available = defaultdict(list)
    for bed in db.scalars(select(Bed).filter_by(status="AVAILABLE", current_admission_id=None).order_by(Bed.id)):
        available[bed.branch_id].append(bed)

    for i, (first, last, gender, diagnosis) in enumerate(PEOPLE):
        branch = branches[i % len(branches)]
        local = [doctor for doctor in doctors if doctor.branch_id == branch.id]
        doctor = (local or doctors)[i % len(local or doctors)]
        code = f"DEMO-OPS-{i+1:03d}"
        start = utc_day_start(today - timedelta(days=18 - i)) + timedelta(hours=11)
        inpatient, active = i < 6, i == 5
        end = start + timedelta(days=i + 1 if inpatient else 0, hours=2)
        bed = bed_for(available[branch.id], occupancy, start, datetime.max if active else end) if inpatient else None
        if inpatient and not bed:
            raise RuntimeError(f"Verified bed capacity is unavailable for {code}.")
        reason = f"{LABEL} {diagnosis}"
        registered = start - timedelta(hours=i + 1)
        patient = add(Patient, code, patient_id=code, first_name=first, last_name=f"{last} {LABEL}",
                      date_of_birth=date(today.year - 25 - i * 4, 2 + i, 5 + i),
                      gender=gender, blood_group=("A+", "B+", "O+", "AB+", "O-")[i % 5],
                      mobile=f"DEMO-OPS-TEL-{i+1:03d}", registered_branch_id=branch.id,
                      consent_status="PENDING", created_at=registered, updated_at=registered)
        encounter = add(Encounter, code, patient_id=patient.id, branch_id=branch.id, attending_doctor_id=doctor.id,
                        encounter_type="IPD" if inpatient else "OPD", status="ACTIVE" if active else "COMPLETED",
                        reason=reason, started_at=start, ended_at=None if active else end, created_at=start, updated_at=end if not active else start)
        add(PatientCondition, code, patient_id=patient.id, condition_name=reason, notes=BATCH,
            onset_date=start.replace(tzinfo=hospital_zone()).date(), recorded_at=start, recorded_by=doctor.id)
        if not inpatient:
            continue
        occupancy[bed.id].append((start, datetime.max if active else end))
        admission = add(Admission, code, admission_number=code, encounter_id=encounter.id, patient_id=patient.id,
                        branch_id=branch.id, attending_doctor_id=doctor.id, admitted_by=actor.id, assigned_bed_id=bed.id,
                        reason=reason, diagnosis_notes=reason, admission_type="OBSERVATION", status="ACTIVE" if active else "DISCHARGED",
                        admitted_at=start, discharged_at=None if active else end, created_at=start, updated_at=start if active else end)
        begin_allocation(db, admission, bed, start)
        db.flush()
        if active:
            bed.status, bed.current_admission_id = "OCCUPIED", admission.id
        else:
            end_allocation(db, admission, end)
            add(Discharge, code, patient_id=patient.id, admission_id=admission.id, attending_doctor_id=doctor.id,
                status="DISCHARGED", discharge_reason=f"{LABEL} Planned demonstration discharge",
                clinical_summary=reason, initiated_by_id=actor.id, approved_by_id=actor.id,
                initiated_at=end, completed_at=end)
        for event, occurred in ([("PATIENT_ADMITTED", start)] if active else [("PATIENT_ADMITTED", start), ("PATIENT_DISCHARGED", end)]):
            add(PatientEvent, f"{code}/{event}", patient_id=patient.id, encounter_id=encounter.id,
                event_type=event, timestamp=occurred, actor_id=actor.id, title=f"{LABEL} {event.replace('_', ' ').title()}",
                description=reason, source_module="SYNTHETIC_DEMO", metadata_json={"seed_batch": BATCH})

    counter = 0
    for form, unit, category, rx, entries in CATALOG:
        for entry in entries.split(";"):
            counter += 1
            name, strength = entry.split("|")
            key = f"DEMO-MED-{counter:03d}"
            medicine = add(Medicine, key, code=key, generic_name=f"{LABEL} {name}", brand_name=None,
                           category=category, strength=strength, dosage_form=form, unit=unit,
                           manufacturer=f"{LABEL} Anvaya Training Inventory", storage="Demo stock; no physical product",
                           restriction="Clinician prescription" if rx else "Training catalogue",
                           requires_prescription=rx, reorder_threshold=12)
            branch = branches[(counter - 1) % len(branches)]
            purchase = 5 + counter % 29
            batch = add(InventoryBatch, key, medicine_id=medicine.id, branch_id=branch.id,
                        batch_number=f"{LABEL} {key}", expiry_date=today + timedelta(days=45 + counter * 3),
                        quantity_on_hand=8 + counter % 62, unit_price=round(purchase * 1.2, 2),
                        purchase_price=purchase, supplier=f"{LABEL} Teaching inventory")
            add(StockMovement, key, batch_id=batch.id, movement_type="RECEIPT", quantity=batch.quantity_on_hand,
                performed_by_id=actor.id, occurred_at=at, notes=f"{LABEL} {BATCH}")

    services = [(f"ROOM_{code}", "INPATIENT ROOM", price) for code, (_, price) in ROOM_TARIFFS.items()]
    services.extend((code, "INPATIENT SERVICES", price) for code, price in (
        ("MD_VISIT", 2000), ("MS_VISIT", 3000), ("ANAESTHETIST", 1500), ("RMO", 1500), ("NURSING", 1500),
    ))
    for branch in branches:
        for code, department, price in services:
            if not db.query(BillingTariff.id).filter_by(branch_id=branch.id, service_code=code).first():
                add(BillingTariff, f"{branch.id}/{code}", branch_id=branch.id, service_code=code,
                    department=f"{LABEL} {department}", unit="UNCONFIRMED", price=price,
                    tax_percent=0, effective_on=today, created_by_id=actor.id)
    summary = {"batch": BATCH, "rows": dict(Counter({k: len(v) for k, v in registry.items()})),
               "active_admissions": 1, "completed_stays": 5, "outpatients": 4, "bookable_doctors": 5 if missing_doctors else len(doctors)}
    db.add(AuditLog(action="OPERATIONS_DEMO_SEEDED", entity_type="SEED_BATCH", entity_id=BATCH,
                    actor_id=actor.id, notes=LABEL, new_state_json={"summary": summary, "records": dict(registry)}))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", required=True, choices=(BATCH,))
    parser.parse_args()
    with SessionLocal.begin() as db:
        url = db.get_bind().url
        if url.host not in {"localhost", "127.0.0.1", "::1"} or url.database != "anvaya_db":
            raise RuntimeError("This seed is authorized only for local anvaya_db.")
        report = run(db)
    print(json.dumps(report, indent=2))
