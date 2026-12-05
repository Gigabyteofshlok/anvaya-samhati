from datetime import datetime
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session, joinedload
from pydantic import BaseModel, Field

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.core.hospital_time import hospital_zone
from app.models.admission import Admission
from app.models.clinical import PatientEvent
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.organization import Branch
from app.models.patient import Patient
from app.models.phase5 import InventoryBatch, Invoice, InvoiceItem, Medicine, Prescription, PrescriptionItem, StockMovement
from app.schemas.phase5 import DispenseCreate, InventoryBatchCreate, MedicineCreate, PrescriptionCreate
from app.services.audit_service import log_audit
from app.services.billing_service import add_event_charge

router = APIRouter(prefix="/pharmacy", tags=["Pharmacy"])


def stock_date():
    return datetime.now(hospital_zone()).date()


def prescription_out(item: Prescription) -> dict:
    return {"id": item.id, "prescription_number": item.prescription_number, "status": item.status,
        "patient_id": item.patient_id, "patient_name": f"{item.patient.first_name} {item.patient.last_name}",
        "patient_code": item.patient.patient_id, "branch_id": item.branch_id,
        "prescribed_by": item.prescribed_by.full_name, "created_at": item.created_at,
        "items": [{"id": line.id, "medicine_id": line.medicine_id, "medicine_name": line.medicine.generic_name,
            "brand_name": line.medicine.brand_name, "quantity": line.quantity, "dispensed_quantity": line.dispensed_quantity,
            "status": line.status, "dosage": line.dosage, "frequency": line.frequency} for line in item.items]}


@router.get("/medicines")
def list_medicines(branch_id: str | None = None, db: Session = Depends(get_db),
                   current_user: User = Depends(require_permission("pharmacy.view"))):
    live = db.query(InventoryBatch.medicine_id, func.sum(InventoryBatch.quantity_on_hand).label("quantity")).filter(
        InventoryBatch.expiry_date >= stock_date(),
    )
    if branch_id:
        live = live.filter(InventoryBatch.branch_id == branch_id)
    live = live.group_by(InventoryBatch.medicine_id).subquery()
    medicines = db.query(Medicine, live.c.quantity).outerjoin(live, Medicine.id == live.c.medicine_id).filter(
        Medicine.is_active.is_(True),
    ).order_by(Medicine.generic_name, Medicine.code).all()
    return [{"id": med.id, "code": med.code, "generic_name": med.generic_name, "brand_name": med.brand_name,
        "category": med.category, "strength": med.strength, "dosage_form": med.dosage_form, "reorder_threshold": med.reorder_threshold,
        "unit": med.unit, "manufacturer": med.manufacturer, "storage": med.storage, "restriction": med.restriction,
        "requires_prescription": med.requires_prescription, "stock_quantity": quantity or 0} for med, quantity in medicines]


@router.post("/medicines", status_code=status.HTTP_201_CREATED)
def create_medicine(data: MedicineCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.manage"))):
    if db.query(Medicine).filter(Medicine.code == data.code).first(): raise HTTPException(409, "Medicine code already exists.")
    item = Medicine(**data.model_dump()); db.add(item); db.flush()
    log_audit(db, action="MEDICINE_CREATED", entity_type="MEDICINE", entity_id=item.id, actor_id=current_user.id, actor_email=current_user.email)
    db.commit(); db.refresh(item); return item


@router.get("/inventory")
def list_inventory(branch_id: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.view"))):
    query = db.query(InventoryBatch).options(joinedload(InventoryBatch.medicine))
    if branch_id: query = query.filter(InventoryBatch.branch_id == branch_id)
    today = stock_date()
    return [{"id": batch.id, "branch_id": batch.branch_id, "medicine_id": batch.medicine_id, "medicine_name": batch.medicine.generic_name, "batch_number": batch.batch_number,
        "expiry_date": batch.expiry_date, "quantity_on_hand": batch.quantity_on_hand, "unit_price": batch.unit_price,
        "purchase_price": batch.purchase_price, "supplier": batch.supplier,
        "is_expired": batch.expiry_date < today, "near_expiry": 0 <= (batch.expiry_date - today).days <= 90} for batch in query.order_by(InventoryBatch.expiry_date).all()]


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
def add_inventory(data: InventoryBatchCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.manage"))):
    if not db.get(Medicine, data.medicine_id): raise HTTPException(404, "Medicine not found.")
    branch = db.query(Branch).filter_by(id=data.branch_id, is_active=True).with_for_update().first()
    if not branch:
        raise HTTPException(404, "Active branch not found.")
    if db.query(InventoryBatch.id).filter_by(branch_id=branch.id, medicine_id=data.medicine_id, batch_number=data.batch_number).first():
        raise HTTPException(409, "This batch already exists; use an audited stock adjustment.")
    batch = InventoryBatch(**data.model_dump()); db.add(batch); db.flush()
    db.add(StockMovement(batch_id=batch.id, movement_type="RECEIPT", quantity=batch.quantity_on_hand, performed_by_id=current_user.id, notes="Initial inventory receipt"))
    log_audit(db, action="INVENTORY_RECEIVED", entity_type="INVENTORY_BATCH", entity_id=batch.id, actor_id=current_user.id, actor_email=current_user.email, branch_id=batch.branch_id)
    db.commit(); return {"id": batch.id, "quantity_on_hand": batch.quantity_on_hand}


class StockAdjustment(BaseModel):
    quantity: int
    reason: str = Field(min_length=5, max_length=500)


@router.post("/inventory/{batch_id}/adjust")
def adjust_stock(batch_id: str, data: StockAdjustment, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("pharmacy.manage"))):
    batch = db.query(InventoryBatch).filter_by(id=batch_id).with_for_update().first()
    if not batch:
        raise HTTPException(404, "Inventory batch not found.")
    if not data.quantity or batch.quantity_on_hand + data.quantity < 0:
        raise HTTPException(422, "Enter a nonzero adjustment that leaves nonnegative stock.")
    before = batch.quantity_on_hand
    batch.quantity_on_hand += data.quantity
    db.add(StockMovement(batch_id=batch.id, movement_type="ADJUSTMENT", quantity=data.quantity,
                        performed_by_id=user.id, notes=data.reason))
    log_audit(db, action="INVENTORY_ADJUSTED", entity_type="INVENTORY_BATCH", entity_id=batch.id,
              actor_id=user.id, branch_id=batch.branch_id, old_state={"stock": before},
              new_state={"stock": batch.quantity_on_hand}, notes=data.reason)
    db.commit()
    return {"quantity_on_hand": batch.quantity_on_hand}


@router.get("/dispensing-history")
def dispensing_history(db: Session = Depends(get_db), user: User = Depends(require_permission("pharmacy.manage"))):
    rows = db.query(StockMovement, PrescriptionItem, Prescription).join(
        PrescriptionItem, StockMovement.prescription_item_id == PrescriptionItem.id,
    ).join(Prescription, Prescription.id == PrescriptionItem.prescription_id).filter(
        StockMovement.movement_type.in_(("DISPENSE", "RETURN")),
    ).order_by(StockMovement.occurred_at.desc(), StockMovement.id).limit(100)
    return [{"id": movement.id, "type": movement.movement_type, "quantity": abs(movement.quantity),
             "medicine": item.medicine.generic_name, "patient": rx.patient.patient_id,
             "batch": movement.batch.batch_number, "occurred_at": movement.occurred_at,
             "reversal_of_id": movement.reversal_of_id} for movement, item, rx in rows]


class DispenseReturn(BaseModel):
    quantity: int = Field(gt=0)
    restock_verified: bool = False
    reason: str = Field(min_length=5, max_length=500)
    request_key: UUID | None = None


@router.post("/dispensing-history/{movement_id}/return")
def return_dispense(movement_id: str, data: DispenseReturn, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("pharmacy.manage"))):
    movement = db.query(StockMovement).filter_by(id=movement_id, movement_type="DISPENSE").with_for_update().first()
    if not movement:
        raise HTTPException(404, "Original dispensing record not found.")
    key = str(data.request_key) if data.request_key else None
    if key:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 91))"), {"key": key})
        prior = db.query(StockMovement).filter_by(request_key=key).one_or_none()
        if prior:
            if (prior.reversal_of_id, prior.quantity, prior.notes) != (movement.id, data.quantity, data.reason):
                raise HTTPException(409, "This request key belongs to a different return.")
            return {"movement_id": prior.id, "replayed": True}
    item = db.query(PrescriptionItem).filter_by(id=movement.prescription_item_id).with_for_update().one()
    batch = db.query(InventoryBatch).filter_by(id=movement.batch_id).with_for_update().one()
    rx = db.query(Prescription).filter_by(id=item.prescription_id).with_for_update().one()
    returned = db.query(func.coalesce(func.sum(StockMovement.quantity), 0)).filter_by(reversal_of_id=movement.id).scalar()
    if returned + data.quantity > -movement.quantity or data.quantity > item.dispensed_quantity:
        raise HTTPException(409, "Return exceeds the unreturned dispensed quantity.")
    charge = db.query(InvoiceItem).filter_by(source_entity_type="STOCK_MOVEMENT", source_entity_id=movement.id).one_or_none()
    if not charge:
        raise HTTPException(409, "Original charge cannot be matched automatically.")
    credited = db.get(Invoice, charge.invoice_id)
    if data.restock_verified and batch.expiry_date < stock_date():
        raise HTTPException(422, "Expired returned products cannot be restocked.")
    if data.restock_verified:
        batch.quantity_on_hand += data.quantity
    item.dispensed_quantity -= data.quantity
    item.status = "PARTIALLY_DISPENSED" if item.dispensed_quantity else "PENDING"
    rx.status = "PARTIALLY_DISPENSED" if any(line.dispensed_quantity for line in rx.items) else "PRESCRIBED"
    returned_row = StockMovement(batch_id=batch.id, prescription_item_id=item.id, movement_type="RETURN",
                                 quantity=data.quantity, performed_by_id=user.id, notes=data.reason,
                                 reversal_of_id=movement.id, request_key=key)
    db.add(returned_row)
    db.flush()
    credit = add_event_charge(db, patient_id=rx.patient_id, branch_id=rx.branch_id,
                              encounter_id=rx.encounter_id, admission_id=rx.admission_id, charge_type="PHARMACY_CREDIT",
                              description=f"Return against {credited.invoice_number}", amount=-charge.unit_price * data.quantity,
                              source_entity_type="STOCK_RETURN", source_entity_id=returned_row.id, quantity=data.quantity,
                              separate_invoice=True)
    log_audit(db, action="DISPENSE_RETURNED", entity_type="STOCK_MOVEMENT", entity_id=returned_row.id,
              actor_id=user.id, branch_id=rx.branch_id, new_state={"original_dispense": movement.id,
                  "quantity": data.quantity, "restocked": data.restock_verified, "credit_invoice": credit.id}, notes=data.reason)
    db.add(PatientEvent(patient_id=rx.patient_id, encounter_id=rx.encounter_id, actor_id=user.id,
                        event_type="MEDICINE_RETURNED", title="Dispensed medication returned",
                        description=f"Quantity {data.quantity}; original dispense {movement.id}", source_module="PHARMACY"))
    db.commit()
    return {"movement_id": returned_row.id, "credit_invoice_id": credit.id, "stock": batch.quantity_on_hand}


@router.get("/prescriptions")
def list_prescriptions(patient_id: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.view"))):
    query = db.query(Prescription).options(joinedload(Prescription.patient), joinedload(Prescription.prescribed_by), joinedload(Prescription.items).joinedload(PrescriptionItem.medicine))
    if patient_id:
        assert_patient_scope(db, current_user, patient_id)
        query = query.filter(Prescription.patient_id == patient_id)
    elif current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink
        link = db.query(PatientPortalLink).filter(PatientPortalLink.user_id == current_user.id).first()
        if not link: return []
        query = query.filter(Prescription.patient_id == link.patient_id)
    return [prescription_out(row) for row in query.order_by(Prescription.created_at.desc()).limit(200).all()]


@router.post("/prescriptions", status_code=status.HTTP_201_CREATED)
def create_prescription(data: PrescriptionCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.manage"))):
    if current_user.role not in {"DOCTOR", "SUPER_ADMIN", "HOSPITAL_ADMIN"}:
        raise HTTPException(403, "A clinician must sign the prescription.")
    patient = db.get(Patient, data.patient_id)
    branch = db.get(Branch, data.branch_id)
    if not patient or not branch or not branch.is_active:
        raise HTTPException(404, "Patient or active branch not found.")
    assert_patient_scope(db, current_user, patient.id)
    admission = db.get(Admission, data.admission_id) if data.admission_id else None
    if data.admission_id and (not admission or admission.patient_id != patient.id or admission.branch_id != branch.id
                              or admission.status != "ACTIVE"):
        raise HTTPException(422, "Admission does not match the active patient and branch.")
    if not data.admission_id:
        candidates = db.query(Admission).filter_by(patient_id=patient.id, branch_id=branch.id, status="ACTIVE")
        if data.encounter_id:
            candidates = candidates.filter_by(encounter_id=data.encounter_id)
        admission = candidates.order_by(
            Admission.admitted_at.desc(), Admission.id,
        ).first()
    encounter_id = data.encounter_id or (admission.encounter_id if admission else None)
    if encounter_id is None:
        active_encounter = db.query(Encounter).filter_by(patient_id=patient.id, branch_id=branch.id, status="ACTIVE").order_by(
            Encounter.started_at.desc(), Encounter.id,
        ).first()
        encounter_id = active_encounter.id if active_encounter else None
    if encounter_id:
        encounter = db.get(Encounter, encounter_id)
        if not encounter or encounter.patient_id != patient.id or encounter.branch_id != branch.id or (
            admission and encounter_id != admission.encounter_id
        ):
            raise HTTPException(422, "Encounter does not match the prescription patient, branch and admission.")
    for line in data.items:
        if not db.get(Medicine, line.medicine_id): raise HTTPException(404, "Medicine not found.")
    prescription = Prescription(prescription_number=f"RX-{uuid4().hex.upper()}", patient_id=data.patient_id,
                                branch_id=data.branch_id, encounter_id=encounter_id, admission_id=admission.id if admission else None,
                                prescribed_by_id=current_user.id, notes=data.notes)
    db.add(prescription); db.flush()
    for line in data.items: db.add(PrescriptionItem(prescription_id=prescription.id, **line.model_dump()))
    db.add(PatientEvent(patient_id=prescription.patient_id, encounter_id=prescription.encounter_id, actor_id=current_user.id, event_type="PRESCRIPTION_CREATED", title="Prescription created", description=prescription.prescription_number, source_module="PHARMACY"))
    db.commit()
    return prescription_out(db.query(Prescription).options(joinedload(Prescription.patient), joinedload(Prescription.prescribed_by), joinedload(Prescription.items).joinedload(PrescriptionItem.medicine)).filter(Prescription.id == prescription.id).one())


@router.post("/prescriptions/items/{item_id}/dispense")
def dispense(item_id: str, data: DispenseCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.manage"))):
    """Stock decrement, dispensing event and pharmacy charge commit together."""
    # Lock only the mutable prescription-item row. PostgreSQL rejects FOR UPDATE
    # over the nullable sides introduced by eager outer joins.
    item = db.query(PrescriptionItem).filter(PrescriptionItem.id == item_id).with_for_update().first()
    batch = db.query(InventoryBatch).filter(InventoryBatch.id == data.batch_id).with_for_update().first()
    if not item or not batch: raise HTTPException(404, "Prescription item or inventory batch not found.")
    prescription = db.query(Prescription).filter_by(id=item.prescription_id).with_for_update().one()
    assert_patient_scope(db, current_user, prescription.patient_id)
    key = str(data.request_key) if data.request_key else None
    if key:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 91))"), {"key": key})
        prior = db.query(StockMovement).filter_by(request_key=key).one_or_none()
        if prior:
            if (prior.movement_type, prior.prescription_item_id, prior.batch_id, prior.quantity) != ("DISPENSE", item.id, batch.id, -data.quantity):
                raise HTTPException(409, "The dispense request key has already been used with different details.")
            return {"item_id": item.id, "status": item.status, "remaining_stock": batch.quantity_on_hand,
                    "movement_id": prior.id, "replayed": True}
    if prescription.status not in {"PRESCRIBED", "PARTIALLY_DISPENSED"}:
        raise HTTPException(409, "Only an open signed prescription can be dispensed.")
    if batch.branch_id != prescription.branch_id:
        raise HTTPException(409, "The inventory batch belongs to a different branch.")
    if batch.medicine_id != item.medicine_id: raise HTTPException(409, "Selected batch does not match the prescribed medicine.")
    if batch.expiry_date < stock_date(): raise HTTPException(409, "Expired inventory cannot be dispensed.")
    outstanding = item.quantity - item.dispensed_quantity
    if data.quantity > outstanding: raise HTTPException(409, "Dispense quantity exceeds prescribed quantity.")
    if data.quantity > batch.quantity_on_hand: raise HTTPException(409, "Insufficient stock in this batch.")
    batch.quantity_on_hand -= data.quantity; item.dispensed_quantity += data.quantity; item.status = "DISPENSED" if item.dispensed_quantity == item.quantity else "PARTIALLY_DISPENSED"
    prescription.status = "DISPENSED" if all(x.dispensed_quantity == x.quantity for x in prescription.items) else "PARTIALLY_DISPENSED"
    movement = StockMovement(batch_id=batch.id, prescription_item_id=item.id, movement_type="DISPENSE", quantity=-data.quantity, performed_by_id=current_user.id, request_key=key)
    db.add(movement)
    db.flush()
    add_event_charge(db, patient_id=prescription.patient_id, branch_id=prescription.branch_id,
                     encounter_id=prescription.encounter_id, admission_id=prescription.admission_id,
                     charge_type="PHARMACY", description=f"Medicine: {item.medicine.generic_name}",
                     amount=round(batch.unit_price * data.quantity, 2), source_entity_type="STOCK_MOVEMENT",
                     source_entity_id=movement.id, quantity=data.quantity, occurred_at=movement.occurred_at,
                     product_id=item.medicine_id)
    db.add(PatientEvent(patient_id=prescription.patient_id, encounter_id=prescription.encounter_id, actor_id=current_user.id, event_type="MEDICINE_DISPENSED", title=f"Medication dispensed: {item.medicine.generic_name}", description=f"Quantity {data.quantity}", source_module="PHARMACY"))
    log_audit(db, action="MEDICINE_DISPENSED", entity_type="PRESCRIPTION_ITEM", entity_id=item.id, actor_id=current_user.id, actor_email=current_user.email, branch_id=prescription.branch_id)
    db.commit(); return {"item_id": item.id, "status": item.status, "remaining_stock": batch.quantity_on_hand, "movement_id": movement.id}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), current_user: User = Depends(require_permission("pharmacy.view"))):
    batches = db.query(InventoryBatch).options(joinedload(InventoryBatch.medicine)).all()
    today = stock_date()
    return {"batches": len(batches), "low_stock": sum(1 for b in batches if b.quantity_on_hand <= b.medicine.reorder_threshold), "expired": sum(1 for b in batches if b.expiry_date < today), "near_expiry": sum(1 for b in batches if 0 <= (b.expiry_date - today).days <= 90), "pending_prescriptions": db.query(Prescription).filter(Prescription.status.in_(["PRESCRIBED", "PARTIALLY_DISPENSED"])).count()}
