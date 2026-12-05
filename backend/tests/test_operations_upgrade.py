from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from app.api.deps import get_db
from app.core.hospital_time import hospital_zone, utc_day_start
from app.main import app
from app.models.admission import Admission, BedAllocation
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.patient import Patient
from app.models.phase5 import BillingTariff, Invoice, InvoiceItem
from app.services.billing_service import accrue_inpatient
from app.services.insurance_coverage import estimate_coverage
from seed.operations_demo import run


def session():
    return next(app.dependency_overrides[get_db]())


def test_operations_seed_is_append_only_and_idempotent():
    db = session()
    before = {p.id for p in db.query(Patient)}
    result = run(db)
    db.flush()
    assert result["rows"]["medicines"] >= 100
    assert result["rows"]["patients"] == 10
    assert result["completed_stays"] == 5 and result["outpatients"] == 4
    assert run(db)["existing_batch"]
    after = {p.id for p in db.query(Patient)}
    assert len(after - before) == 10 and not before - after
    allocations = db.query(BedAllocation).all()
    assert len(allocations) == 6
    assert len({row.bed_id for row in allocations if not row.ended_at}) == 1


def test_appointment_slots_reschedule_and_checkin(client, admin_headers):
    base = "/api/v1/appointments"
    doctor = next(row for row in client.get(f"{base}/doctors", headers=admin_headers).json() if row["bookable"])
    day = datetime.now(hospital_zone()).date() + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    slots = client.get(f"{base}/doctors/{doctor['id']}/slots", params={"day": day.isoformat()}, headers=admin_headers).json()
    patient = session().query(Patient).first()
    payload = {"doctor_id": doctor["id"], "patient_id": patient.id, "scheduled_time": slots["slots"][0],
               "duration_minutes": slots["duration_minutes"], "reason": "Synthetic test consultation"}
    assert client.post(base, json={**payload, "scheduled_time": f"{day.isoformat()}T02:00:00+05:30"}, headers=admin_headers).status_code == 422
    booked = client.post(base, json=payload, headers=admin_headers)
    assert booked.status_code == 200, booked.text
    assert client.post(base, json=payload, headers=admin_headers).status_code == 409
    identifier = booked.json()["id"]
    assert client.patch(f"{base}/{identifier}/schedule", json={"scheduled_time": slots["slots"][1]},
                        headers=admin_headers).json()["scheduled_time"] == slots["slots"][1]
    checked_in = client.patch(f"{base}/{identifier}/status", json={"status": "CHECKED_IN"}, headers=admin_headers).json()
    encounter = session().get(Encounter, checked_in["encounter_id"])
    assert encounter.patient_id == patient.id and encounter.branch_id == doctor["branch_id"]
    second = client.post(base, json=payload, headers=admin_headers).json()
    assert client.patch(f"{base}/{second['id']}/status", json={"status": "CANCELLED"},
                        headers=admin_headers).json()["status"] == "CANCELLED"


def test_daily_tariffs_icu_transfer_and_idempotency():
    db = session()
    run(db)
    db.flush()
    admission = db.query(Admission).filter_by(admission_number="DEMO-OPS-001").one()
    allocation = db.query(BedAllocation).filter_by(admission_id=admission.id).one()
    actor = db.query(User).filter_by(role="SUPER_ADMIN").first()
    day = datetime.now(hospital_zone()).date() - timedelta(days=10)
    start = utc_day_start(day)
    allocation.started_at, allocation.ended_at, allocation.tariff_code = start, start + timedelta(days=5), "ROOM_PRIVATE"
    admission.admitted_at, admission.discharged_at = start, start + timedelta(days=7)
    db.add(BedAllocation(admission_id=admission.id, bed_id=allocation.bed_id,
                         started_at=allocation.ended_at, ended_at=admission.discharged_at, tariff_code="ROOM_ICU"))
    for code, price in (("ROOM_PRIVATE", 15000), ("ROOM_ICU", 20000)):
        db.add(BillingTariff(branch_id=admission.branch_id, service_code=code, department="ROOM",
                             unit="DAY", price=price, tax_percent=0, effective_on=day,
                             created_by_id=actor.id, approved_by_id=actor.id, approved_at=datetime.now(timezone.utc)))
    db.flush()
    assert accrue_inpatient(db, admission)["posted"] == 7
    invoice = db.query(Invoice).filter_by(admission_id=admission.id).one()
    assert invoice.total_amount == 115000
    assert accrue_inpatient(db, admission)["posted"] == 0
    assert db.query(InvoiceItem).filter_by(invoice_id=invoice.id).count() == 7


def test_coverage_quote_does_not_approve_or_decrement_balance():
    from app.models.phase6 import InsurancePolicy
    from app.schemas.phase6 import CoverageRules

    db = session()
    invoice = db.query(Invoice).first()
    if not invoice:
        from app.services.billing_service import add_event_charge
        patient = db.query(Patient).first()
        invoice = add_event_charge(db, patient_id=patient.id, branch_id=patient.registered_branch_id,
                                   charge_type="LAB", description="Training charge", amount=1000,
                                   source_entity_type="TRAINING", source_entity_id=str(uuid4()))
        db.flush()
    invoice.subtotal, invoice.total_amount = 1000, 1000
    invoice.items = [InvoiceItem(id=str(uuid4()), charge_type="LAB", amount=800, description="CBC", unit_price=800),
                     InvoiceItem(id=str(uuid4()), charge_type="PHARMACY", amount=200, description="Medicine", unit_price=200)]
    today = datetime.now(hospital_zone()).date()
    policy = InsurancePolicy(id=str(uuid4()), coverage_amount=2000, status="ACTIVE",
                             valid_from=today - timedelta(days=90), valid_to=today,
                             coverage_rules=CoverageRules(covered_types=["LAB"], deductible=100,
                                                          copay_percent=20, preauthorization_required=True).model_dump())
    quote = estimate_coverage(db, invoice, policy)
    assert quote["status"] == "PREAUTHORIZATION_PENDING"
    assert quote["eligible"] == Decimal(800) and quote["potential_insurer"] == Decimal(560)
    assert quote["available_coverage"] == Decimal(2000)
    policy.valid_to = today - timedelta(days=90)
    assert estimate_coverage(db, invoice, policy)["eligible"] == 0


def test_partial_dispense_retry_and_return_do_not_duplicate_charges(client, admin_headers):
    db = session()
    run(db)
    db.flush()
    from app.models.phase5 import InventoryBatch, Medicine, StockMovement

    batch = db.query(InventoryBatch).join(Medicine).filter(Medicine.code == "DEMO-MED-001").one()
    patient = db.query(Patient).filter_by(registered_branch_id=batch.branch_id).first()
    opened = client.post("/api/v1/pharmacy/prescriptions", headers=admin_headers, json={
        "patient_id": patient.id, "branch_id": batch.branch_id,
        "items": [{"medicine_id": batch.medicine_id, "quantity": 4}],
    })
    assert opened.status_code == 201, opened.text
    item = opened.json()["items"][0]["id"]
    base = "/api/v1/pharmacy/prescriptions/items/" + item + "/dispense"
    payload = {"batch_id": batch.id, "quantity": 2, "request_key": str(uuid4())}
    original_stock = batch.quantity_on_hand
    first = client.post(base, headers=admin_headers, json=payload)
    assert first.status_code == 200 and first.json()["remaining_stock"] == original_stock - 2
    movement = first.json()["movement_id"]
    assert client.post(base, headers=admin_headers, json=payload).json()["movement_id"] == movement
    charge = db.query(InvoiceItem).filter_by(source_entity_id=movement).one()
    invoice = db.get(Invoice, charge.invoice_id)
    before = invoice.total_amount
    returned = {"quantity": 1, "request_key": str(uuid4()), "restock_verified": True,
                "reason": "Sealed demonstration return"}
    route = f"/api/v1/pharmacy/dispensing-history/{movement}/return"
    response = client.post(route, headers=admin_headers, json=returned)
    assert response.status_code == 200, response.text
    assert response.json()["stock"] == original_stock - 1
    assert client.post(route, headers=admin_headers, json=returned).json()["replayed"]
    assert db.query(StockMovement).filter_by(reversal_of_id=movement).count() == 1
    assert db.get(Invoice, response.json()["credit_invoice_id"]).status == "CREDIT_NOTE"
    assert db.get(Invoice, invoice.id).total_amount == before


def test_invoice_reversal_keeps_issued_items_and_balances_with_credit(client, admin_headers):
    from app.services.billing_service import add_event_charge

    db = session()
    patient = db.query(Patient).first()
    invoice = add_event_charge(db, patient_id=patient.id, branch_id=patient.registered_branch_id,
                               charge_type="TEST", description="Demonstration charge", amount=500,
                               source_entity_type="TEST", source_entity_id=str(uuid4()))
    db.flush()
    url = f"/api/v1/billing/invoices/{invoice.id}"
    reason = {"reason": "Demonstration invoice correction"}
    provisional = client.post(url + "/state/provisional", json=reason, headers=admin_headers)
    assert provisional.status_code == 200 and provisional.json()["display_status"] == "PROVISIONAL"
    finalized = client.post(url + "/finalize", headers=admin_headers)
    assert finalized.status_code == 200 and finalized.json()["display_status"] == "ISSUED"
    original_items = finalized.json()["items"]
    reversed_invoice = client.post(url + "/state/reverse", json=reason, headers=admin_headers)
    assert reversed_invoice.status_code == 200, reversed_invoice.text
    result = reversed_invoice.json()
    assert result["status"] == "REVERSED" and result["items"] == original_items
    credit = db.get(Invoice, result["credit_invoice_id"])
    assert credit.status == "CREDIT_NOTE" and credit.total_amount == -500
    assert client.post(url + "/state/reverse", json=reason, headers=admin_headers).status_code == 409


def test_bed_transfer_closes_previous_interval(client, admin_headers):
    from app.models.bed import Bed

    db = session()
    run(db)
    db.flush()
    admission = db.query(Admission).filter_by(admission_number="DEMO-OPS-006").one()
    original_bed = admission.assigned_bed_id
    target = db.query(Bed).filter_by(branch_id=admission.branch_id, status="AVAILABLE").first()
    path = f"/api/v1/admissions/{admission.id}/bed"
    moved = client.post(path, headers=admin_headers, json={"bed_id": target.id})
    assert moved.status_code == 200, moved.text
    assert moved.json()["assigned_bed_id"] == target.id
    intervals = db.query(BedAllocation).filter_by(admission_id=admission.id).order_by(BedAllocation.started_at).all()
    assert len(intervals) == 2 and intervals[0].ended_at == intervals[1].started_at
    assert intervals[1].ended_at is None
    assert db.get(Bed, original_bed).status == "CLEANING"
    assert db.get(Bed, target.id).current_admission_id == admission.id
