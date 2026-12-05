from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from pydantic import BaseModel, Field
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.models.audit import AuditLog
from app.models.clinical import ClinicalNote, PatientEvent
from app.models.identity import User
from app.models.phase5 import BillingTariff, Invoice, InvoiceItem, LabOrder, Payment, PatientAccount, Prescription, PrescriptionItem, StockMovement
from app.models.organization import Branch
from app.schemas.phase5 import PaymentCreate
from app.services.audit_service import log_audit

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.get("/patient-directory")
def billing_directory(q: str | None = None, branch_id: str | None = None, status_filter: str | None = None,
                      limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
                      db: Session = Depends(get_db), user: User = Depends(require_permission("billing.view"))):
    from app.api.v1.patients import get_patients
    from app.models.phase6 import InsurancePolicy
    from app.services.billing_service import local_day

    patients = get_patients(q=q, branch_id=branch_id, status_filter=status_filter, limit=limit, offset=offset,
                            registered_from=None, registered_to=None, db=db, current_user=user)
    ids = [patient.id for patient in patients]
    totals = {row.patient_id: row for row in db.query(Invoice.patient_id, func.max(Invoice.created_at).label("last"),
              func.sum(Invoice.total_amount - Invoice.paid_amount).label("due")).filter(
        Invoice.patient_id.in_(ids), Invoice.status != "CANCELLED",
    ).group_by(Invoice.patient_id)}
    today = local_day(datetime.now(timezone.utc))
    active = {patient_id for (patient_id,) in db.query(InsurancePolicy.patient_id).filter(
        InsurancePolicy.patient_id.in_(ids), InsurancePolicy.status == "ACTIVE",
        InsurancePolicy.valid_from <= today, InsurancePolicy.valid_to >= today,
    ).distinct()}
    return [{**patient.model_dump(), "outstanding_balance": round(totals[patient.id].due, 2) if patient.id in totals else 0,
             "last_invoice_at": totals[patient.id].last if patient.id in totals else None,
             "insurance_status": "ACTIVE_POLICY" if patient.id in active else "NO_ACTIVE_POLICY"}
            for patient in patients]


@router.post("/admissions/{admission_id}/daily-charges")
def post_daily_charges(admission_id: str, db: Session = Depends(get_db),
                       user: User = Depends(require_permission("billing.manage"))):
    from app.models.admission import Admission
    from app.services.billing_service import accrue_inpatient

    admission = db.query(Admission).filter_by(id=admission_id).with_for_update().first()
    if not admission:
        raise HTTPException(404, "Admission not found.")
    assert_patient_scope(db, user, admission.patient_id)
    if admission.status not in {"ACTIVE", "DISCHARGED"}:
        raise HTTPException(409, "An active or completed stay is required.")
    result = accrue_inpatient(db, admission)
    if result["posted"]:
        log_audit(db, action="INPATIENT_DAILY_CHARGES_POSTED", entity_type="ADMISSION", entity_id=admission.id,
                  actor_id=user.id, branch_id=admission.branch_id, new_state=result)
    db.commit()
    return result


@router.get("/admissions/{admission_id}/current-tariff")
def current_inpatient_rate(admission_id: str, db: Session = Depends(get_db),
                          user: User = Depends(require_permission("billing.view"))):
    from app.models.admission import Admission, BedAllocation
    from app.services.billing_service import active_tariff
    admission = db.get(Admission, admission_id)
    if not admission:
        raise HTTPException(404, "Admission not found.")
    assert_patient_scope(db, user, admission.patient_id)
    allocation = db.query(BedAllocation).filter_by(admission_id=admission.id, ended_at=None).first()
    tariff = active_tariff(db, admission.branch_id, allocation.tariff_code, datetime.now(timezone.utc)) if allocation and allocation.tariff_code else None
    return {"tariff_code": allocation.tariff_code if allocation else None, "verified_allocation": allocation is not None,
            "price": float(tariff.price) if tariff and tariff.unit == "DAY" else None}


NOTE_SERVICE_CODES = {
    "PROGRESS_NOTE": ("MD_VISIT", "MS_VISIT", "RMO"),
    "INITIAL_ASSESSMENT": ("MD_VISIT", "MS_VISIT", "RMO"),
    "NURSING_NOTE": ("NURSING",),
    "PROCEDURE_NOTE": ("ANAESTHETIST",),
}


@router.get("/patients/{patient_id}/billable-notes")
def billable_notes(patient_id: str, db: Session = Depends(get_db),
                   user: User = Depends(require_permission("billing.manage"))):
    assert_patient_scope(db, user, patient_id)
    rows = db.query(ClinicalNote).filter(ClinicalNote.patient_id == patient_id, ClinicalNote.admission_id.is_not(None),
                                        ClinicalNote.note_type.in_(NOTE_SERVICE_CODES)).order_by(ClinicalNote.created_at.desc()).limit(50)
    return [{"id": note.id, "type": note.note_type, "date": note.created_at, "codes": NOTE_SERVICE_CODES[note.note_type]}
            for note in rows]


class ConfirmedClinicalService(BaseModel):
    note_id: str
    service_code: str
    verified: bool = False


@router.post("/patients/{patient_id}/confirmed-service")
def post_confirmed_service(patient_id: str, data: ConfirmedClinicalService, db: Session = Depends(get_db),
                           user: User = Depends(require_permission("billing.manage"))):
    from sqlalchemy import text
    from app.models.admission import Admission
    from app.services.billing_service import active_tariff, add_event_charge, local_day

    assert_patient_scope(db, user, patient_id)
    note = db.get(ClinicalNote, data.note_id)
    if not note or note.patient_id != patient_id or data.service_code not in NOTE_SERVICE_CODES.get(note.note_type, ()):
        raise HTTPException(422, "Select a matching documented service for this patient.")
    admission = db.get(Admission, note.admission_id) if note.admission_id else None
    if not data.verified or not admission or admission.patient_id != patient_id or admission.encounter_id != note.encounter_id:
        raise HTTPException(422, "Verify that the service was rendered and linked to this admission.")
    if note.created_at < admission.admitted_at or (admission.discharged_at and note.created_at > admission.discharged_at):
        raise HTTPException(422, "The service note date falls outside the admission.")
    unit = "DAY" if data.service_code in {"RMO", "NURSING"} else "PROCEDURE" if data.service_code == "ANAESTHETIST" else "VISIT"
    tariff = active_tariff(db, admission.branch_id, data.service_code, note.created_at)
    if not tariff or tariff.unit != unit:
        raise HTTPException(409, "An approved tariff with the matching billing unit is required.")
    key = note.id if unit != "DAY" else str(uuid5(NAMESPACE_URL, f"{admission.id}/{data.service_code}/{local_day(note.created_at)}"))
    db.execute(text("SELECT pg_advisory_xact_lock(527410281)"))
    billed_note = db.query(AuditLog).filter_by(action="CLINICAL_SERVICE_CHARGED", entity_id=note.id).first()
    if billed_note:
        if billed_note.new_state_json["service_code"] != data.service_code:
            raise HTTPException(409, "This note already supports a different charge.")
        return {**billed_note.new_state_json, "replayed": True}
    invoice = add_event_charge(db, patient_id=patient_id, branch_id=admission.branch_id, admission_id=admission.id,
                               encounter_id=admission.encounter_id, charge_type="STAFF_SERVICE", description=data.service_code,
                               amount=0, source_entity_type="CLINICAL_SERVICE", source_entity_id=key,
                               tariff=tariff, occurred_at=note.created_at)
    result = {"invoice_id": invoice.id, "service_code": data.service_code}
    log_audit(db, action="CLINICAL_SERVICE_CHARGED", entity_type="CLINICAL_NOTE", entity_id=note.id,
              actor_id=user.id, branch_id=admission.branch_id, new_state=result)
    db.commit()
    return result


def invoice_out(invoice: Invoice) -> dict:
    status = invoice.status
    if status in {"OPEN", "PROVISIONAL"}:
        status = "PARTIALLY_PAID" if invoice.paid_amount > 0 else "ISSUED" if invoice.finalized_at else (
            "DRAFT" if status == "OPEN" else "PROVISIONAL"
        )
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "status": invoice.status,
        "display_status": status,
        "patient_id": invoice.patient_id,
        "admission_id": invoice.admission_id,
        "encounter_id": invoice.encounter_id,
        "patient_name": (
            f"{invoice.patient.first_name} {invoice.patient.last_name}"
        ),
        "subtotal": invoice.subtotal,
        "discount_amount": invoice.discount_amount,
        "tax_amount": invoice.tax_amount,
        "total_amount": invoice.total_amount,
        "paid_amount": invoice.paid_amount,
        "outstanding_balance": 0 if invoice.status in {"CANCELLED", "REVERSED", "CREDIT_NOTE"} else round(
            invoice.total_amount - invoice.paid_amount,
            2,
        ),
        "created_at": invoice.created_at,
        "finalized_at": invoice.finalized_at,
        "items": [
            {
                "id": row.id,
                "charge_type": row.charge_type,
                "description": row.description,
                "quantity": row.quantity,
                "unit_price": row.unit_price,
                "amount": row.amount,
                "source_entity_type": row.source_entity_type,
                "source_entity_id": row.source_entity_id,
                "tariff_snapshot": row.tariff_snapshot,
            }
            for row in invoice.items
        ],
        "payments": [
            {
                "id": row.id,
                "amount": row.amount,
                "method": row.payment_method,
                "received_at": row.received_at,
                "reference_number": row.reference_number,
            }
            for row in invoice.payments
        ],
    }


@router.get("/invoices")
def list_invoices(
    patient_id: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_permission("billing.view")
    ),
):
    query = db.query(Invoice).options(
        joinedload(Invoice.patient),
        joinedload(Invoice.items),
        joinedload(Invoice.payments),
    )

    if patient_id:
        assert_patient_scope(
            db,
            current_user,
            patient_id,
        )
        query = query.filter(
            Invoice.patient_id == patient_id
        )

    elif current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink

        link = (
            db.query(PatientPortalLink)
            .filter(
                PatientPortalLink.user_id == current_user.id
            )
            .first()
        )

        if not link:
            return []

        query = query.filter(
            Invoice.patient_id == link.patient_id
        )

    return [
        invoice_out(row)
        for row in query
        .order_by(Invoice.created_at.desc())
        .limit(200)
        .all()
    ]


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_permission("billing.view")
    ),
):
    invoice = (
        db.query(Invoice)
        .options(
            joinedload(Invoice.patient),
            joinedload(Invoice.items),
            joinedload(Invoice.payments),
        )
        .filter(Invoice.id == invoice_id)
        .first()
    )

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Invoice not found.",
        )

    assert_patient_scope(
        db,
        current_user,
        invoice.patient_id,
    )

    return invoice_out(invoice)


@router.get("/patients/{patient_id}/reconciliation")
def reconcile_patient(patient_id: str, db: Session = Depends(get_db),
                      user: User = Depends(require_permission("billing.manage"))):
    """Identify missing or duplicate links without issuing charges."""
    from app.models.patient import Patient
    from app.models.clinical_ai import ImagingStudy

    assert_patient_scope(db, user, patient_id)
    if not db.get(Patient, patient_id):
        raise HTTPException(404, "Patient not found.")
    findings = []
    links = {}
    for item in db.query(InvoiceItem).join(Invoice).filter(Invoice.patient_id == patient_id):
        if item.source_entity_id:
            links.setdefault((item.source_entity_type, item.source_entity_id), []).append(item.id)
    for (kind, source), items in links.items():
        if len(items) > 1 and kind != "PRESCRIPTION_ITEM":
            findings.append({"severity": "HIGH", "finding": "Multiple charges share a source",
                             "source": source, "reason": f"{len(items)} invoice items reference {kind}.",
                             "action": "Review the source and use the authorized adjustment workflow."})
    labs = db.query(LabOrder).options(joinedload(LabOrder.test)).filter(
        LabOrder.patient_id == patient_id, LabOrder.status.in_(["VERIFIED", "COMPLETED"])
    )
    for order in labs:
        if (order.clinical_notes or "").startswith("[SYNTHETIC DEMO]"):
            continue
        if ("LAB_ORDER", order.id) not in links and order.test and order.test.price > 0:
            findings.append({"severity": "REVIEW", "finding": "Completed lab has no linked charge",
                             "source": order.id, "reason": order.order_number,
                             "action": "Check tariff eligibility and billing history."})
    movements = db.query(StockMovement).join(PrescriptionItem, StockMovement.prescription_item_id == PrescriptionItem.id).join(
        Prescription, PrescriptionItem.prescription_id == Prescription.id
    ).filter(Prescription.patient_id == patient_id, StockMovement.movement_type == "DISPENSE")
    for movement in movements:
        if ("STOCK_MOVEMENT", movement.id) in links:
            continue
        legacy = ("PRESCRIPTION_ITEM", movement.prescription_item_id) in links
        findings.append({"severity": "REVIEW", "finding": "Legacy pharmacy charge needs matching" if legacy else "Dispense has no linked charge",
                         "source": movement.id, "reason": "No invoice item links directly to this stock movement.",
                         "action": "Compare quantities and previous charges before posting any adjustment."})
    for study in db.query(ImagingStudy).filter_by(patient_id=patient_id, status="REPORTED"):
        if (study.study_metadata_json or {}).get("synthetic"):
            continue
        if ("IMAGING_STUDY", study.id) not in links:
            findings.append({"severity": "REVIEW", "finding": "Reported imaging has no linked charge",
                             "source": study.id, "reason": "The completed report has no source-linked invoice item.",
                             "action": "Check the applicable radiology tariff and billing policy."})
    return {"findings": findings}


@router.get("/invoices/{invoice_id}/document")
def download_invoice(invoice_id: str, payment_id: str | None = None, provisional: bool = False, db: Session = Depends(get_db),
                     user: User = Depends(require_permission("billing.view"))):
    from app.models.organization import Branch
    from app.services.billing_documents import render_billing_document

    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(404, "Invoice not found.")
    assert_patient_scope(db, user, invoice.patient_id)
    if provisional and (payment_id or invoice.status not in {"OPEN", "PROVISIONAL"}):
        raise HTTPException(409, "A provisional estimate requires an open invoice without a receipt selection.")
    payment = None
    if payment_id:
        payment = db.query(Payment).filter_by(id=payment_id, invoice_id=invoice.id, status="COMPLETED").first()
        if not payment:
            raise HTTPException(404, "Completed payment not found for this invoice.")
    branch = db.get(Branch, invoice.branch_id)
    from app.models.admission import Admission
    stay = db.query(Admission).filter_by(id=invoice.admission_id, patient_id=invoice.patient_id,
                                         branch_id=invoice.branch_id).one_or_none() if invoice.admission_id else None
    document = render_billing_document(invoice, branch, payment, provisional=provisional, admission=stay)
    return Response(document, media_type="application/pdf",
                    headers={"Cache-Control": "private, no-store",
                             "Content-Disposition": 'attachment; filename="billing-document.pdf"'})


class TariffDraft(BaseModel):
    branch_id: str
    service_code: str = Field(pattern=r"^[A-Z0-9_]{2,60}$")
    department: str = Field(min_length=2, max_length=80)
    unit: str = Field(pattern="^(DAY|VISIT|PROCEDURE|ITEM|UNCONFIRMED)$")
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    tax_percent: Decimal = Field(ge=0, le=100, decimal_places=2)
    effective_on: date


def tariff_administrator(user: User = Depends(require_permission("billing.manage"))):
    if user.role not in {"SUPER_ADMIN", "HOSPITAL_ADMIN"}:
        raise HTTPException(403, "Tariff administration requires a hospital administrator.")
    return user


@router.get("/tariffs")
def list_tariffs(db: Session = Depends(get_db), user: User = Depends(require_permission("billing.manage"))):
    return db.query(BillingTariff).order_by(BillingTariff.created_at.desc()).limit(200).all()


@router.post("/tariffs", status_code=201)
def create_tariff(payload: TariffDraft, db: Session = Depends(get_db), user: User = Depends(tariff_administrator)):
    if not db.get(Branch, payload.branch_id):
        raise HTTPException(404, "Branch not found.")
    tariff = BillingTariff(**payload.model_dump(), created_by_id=user.id)
    db.add(tariff)
    db.flush()
    log_audit(db, action="TARIFF_DRAFT_CREATED", entity_type="BILLING_TARIFF", entity_id=tariff.id,
              actor_id=user.id, branch_id=tariff.branch_id, new_state=payload.model_dump(mode="json"))
    db.commit()
    db.refresh(tariff)
    return tariff


@router.patch("/tariffs/{tariff_id}")
def edit_tariff(tariff_id: str, payload: TariffDraft, db: Session = Depends(get_db),
                user: User = Depends(tariff_administrator)):
    tariff = db.query(BillingTariff).filter_by(id=tariff_id).with_for_update().first()
    if not tariff:
        raise HTTPException(404, "Tariff not found.")
    if tariff.approved_at or tariff.retired_at:
        raise HTTPException(409, "Only a draft tariff can be edited.")
    if not db.get(Branch, payload.branch_id):
        raise HTTPException(404, "Branch not found.")
    for field, value in payload.model_dump().items():
        setattr(tariff, field, value)
    log_audit(db, action="TARIFF_DRAFT_EDITED", entity_type="BILLING_TARIFF", entity_id=tariff.id,
              actor_id=user.id, branch_id=tariff.branch_id, new_state=payload.model_dump(mode="json"))
    db.commit()
    return tariff


@router.post("/tariffs/{tariff_id}/{action}")
def decide_tariff(tariff_id: str, action: str, db: Session = Depends(get_db), user: User = Depends(tariff_administrator)):
    if action not in {"approve", "retire"}:
        raise HTTPException(404, "Unknown tariff action.")
    tariff = db.query(BillingTariff).filter_by(id=tariff_id).with_for_update().first()
    if not tariff:
        raise HTTPException(404, "Tariff not found.")
    if tariff.retired_at or (action == "approve" and (tariff.approved_at or tariff.unit == "UNCONFIRMED")):
        raise HTTPException(409, "Tariff cannot enter the requested state.")
    now = datetime.now(timezone.utc)
    if action == "approve":
        tariff.approved_by_id = user.id
        tariff.approved_at = now
    else:
        tariff.retired_at = now
    log_audit(db, action=f"TARIFF_{'APPROVED' if action == 'approve' else 'RETIRED'}", entity_type="BILLING_TARIFF",
              entity_id=tariff.id, actor_id=user.id, branch_id=tariff.branch_id)
    db.commit()
    db.refresh(tariff)
    return tariff


@router.post("/invoices/{invoice_id}/finalize")
def finalize_invoice(invoice_id: str, db: Session = Depends(get_db), user: User = Depends(require_permission("billing.manage"))):
    invoice = db.query(Invoice).filter_by(id=invoice_id).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found.")
    assert_patient_scope(db, user, invoice.patient_id)
    if not invoice.finalized_at:
        if invoice.status not in {"OPEN", "PROVISIONAL"} or not invoice.items:
            raise HTTPException(409, "Only an open invoice with charges can be finalized.")
        invoice.finalized_at = datetime.now(timezone.utc)
        invoice.finalized_by_id = user.id
        log_audit(db, action="INVOICE_FINALIZED", entity_type="INVOICE", entity_id=invoice.id,
                  actor_id=user.id, branch_id=invoice.branch_id,
                  new_state={"total_amount": invoice.total_amount, "items": [item.id for item in invoice.items]})
        db.commit()
    return invoice_out(invoice)


class InvoiceStateChange(BaseModel):
    reason: str = Field(min_length=5, max_length=140)


@router.post("/invoices/{invoice_id}/state/{action}")
def change_invoice_state(invoice_id: str, action: str, data: InvoiceStateChange, db: Session = Depends(get_db),
                         user: User = Depends(require_permission("billing.manage"))):
    from sqlalchemy import text
    from app.services.billing_service import add_event_charge, money

    if action not in {"provisional", "cancel", "reverse"}:
        raise HTTPException(404, "Unknown invoice action.")
    db.execute(text("SELECT pg_advisory_xact_lock(527410281)"))
    invoice = db.query(Invoice).filter_by(id=invoice_id).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found.")
    assert_patient_scope(db, user, invoice.patient_id)
    if invoice.status not in {"OPEN", "PROVISIONAL"} or invoice.paid_amount:
        raise HTTPException(409, "Only unpaid open invoices support this action.")
    old = invoice.status
    if action == "reverse":
        if not invoice.finalized_at or invoice.total_amount <= 0:
            raise HTTPException(409, "Only an issued invoice with a positive total can be reversed.")
        credit = add_event_charge(db, patient_id=invoice.patient_id, branch_id=invoice.branch_id,
                                  encounter_id=invoice.encounter_id, admission_id=invoice.admission_id,
                                  charge_type="INVOICE_CREDIT", description=f"Reversal {invoice.invoice_number}: {data.reason}",
                                  amount=-invoice.total_amount, source_entity_type="INVOICE_REVERSAL",
                                  source_entity_id=invoice.id, separate_invoice=True)
        invoice.status = "REVERSED"
        details = {"credit_invoice_id": credit.id}
    else:
        if invoice.finalized_at:
            raise HTTPException(409, "An issued invoice requires a reversal.")
        details = {}
        if action == "cancel":
            account = db.query(PatientAccount).filter_by(id=invoice.patient_account_id).with_for_update().one()
            account.balance = float(money(account.balance) - money(invoice.total_amount))
            invoice.status = "CANCELLED"
        else:
            invoice.status = "PROVISIONAL"
    log_audit(db, action="INVOICE_STATE_CHANGED", entity_type="INVOICE", entity_id=invoice.id,
              actor_id=user.id, branch_id=invoice.branch_id, old_state={"status": old},
              new_state={"status": invoice.status, **details}, notes=data.reason)
    db.commit()
    return {**invoice_out(invoice), **details}


class InvoiceDiscount(BaseModel):
    mode: str = Field(pattern="^(FIXED|PERCENT)$")
    value: float = Field(ge=0, allow_inf_nan=False)
    reason: str = Field(min_length=5, max_length=500)


@router.patch("/invoices/{invoice_id}/discount")
def update_discount(invoice_id: str, data: InvoiceDiscount, db: Session = Depends(get_db),
                    user: User = Depends(require_permission("billing.manage"))):
    invoice = db.query(Invoice).filter_by(id=invoice_id).with_for_update().first()
    if not invoice:
        raise HTTPException(404, "Invoice not found.")
    assert_patient_scope(db, user, invoice.patient_id)
    if invoice.status not in {"OPEN", "PROVISIONAL"} or invoice.paid_amount or invoice.finalized_at:
        raise HTTPException(409, "Discounts can only be revised before payment on an open invoice.")
    discount = round(invoice.subtotal * data.value / 100 if data.mode == "PERCENT" else data.value, 2)
    if discount > invoice.subtotal or (data.mode == "PERCENT" and data.value > 100):
        raise HTTPException(422, "Discount cannot exceed gross charges.")
    account = db.query(PatientAccount).filter_by(id=invoice.patient_account_id).with_for_update().one()
    previous = {"discount_amount": invoice.discount_amount, "total_amount": invoice.total_amount}
    invoice.discount_amount = discount
    invoice.total_amount = round(invoice.subtotal - discount + invoice.tax_amount, 2)
    account.balance = round(account.balance + invoice.total_amount - previous["total_amount"], 2)
    log_audit(db, action="INVOICE_DISCOUNT_UPDATED", entity_type="INVOICE", entity_id=invoice.id,
              actor_id=user.id, actor_email=user.email, branch_id=invoice.branch_id, notes=data.reason.strip(),
              old_state=previous, new_state={"discount_amount": discount, "total_amount": invoice.total_amount})
    db.commit()
    return invoice_out(invoice)


@router.post(
    "/invoices/{invoice_id}/payments",
    status_code=status.HTTP_201_CREATED,
)
def record_payment(
    invoice_id: str,
    data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_permission("billing.manage")
    ),
):
    try:
        # ---------------------------------------------------------
        # 1. Lock ONLY the invoice row.
        #
        # Do NOT joinedload Invoice.account here.
        # PostgreSQL rejects:
        # LEFT OUTER JOIN + FOR UPDATE
        # ---------------------------------------------------------
        invoice = (
            db.query(Invoice)
            .filter(Invoice.id == invoice_id)
            .with_for_update()
            .first()
        )

        if not invoice:
            raise HTTPException(
                status_code=404,
                detail="Invoice not found.",
            )

        assert_patient_scope(db, current_user, invoice.patient_id)
        reference = (data.reference_number or "").strip()
        if data.payment_method != "CASH" and (not data.verified_externally or not reference):
            raise HTTPException(422, "Confirm external settlement and enter its reference before recording this payment.")
        if reference and db.query(Payment.id).filter_by(invoice_id=invoice.id, payment_method=data.payment_method, reference_number=reference).first():
            raise HTTPException(409, "That payment reference is already recorded on this invoice.")

        if invoice.status not in {"OPEN", "PROVISIONAL"}:
            raise HTTPException(
                status_code=409,
                detail="This invoice does not accept payments.",
            )

        # ---------------------------------------------------------
        # 2. Validate payment amount
        # ---------------------------------------------------------
        due = round(
            float(invoice.total_amount)
            - float(invoice.paid_amount),
            2,
        )

        amount = round(float(data.amount), 2)

        if amount <= 0:
            raise HTTPException(
                status_code=422,
                detail="Payment amount must be greater than zero.",
            )

        if due <= 0:
            raise HTTPException(
                status_code=409,
                detail="Invoice has no outstanding balance.",
            )

        if amount > due:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Payment exceeds invoice balance. "
                    f"Outstanding balance is ₹{due:.2f}."
                ),
            )

        # ---------------------------------------------------------
        # 3. Lock PatientAccount separately.
        #
        # This avoids the PostgreSQL outer-join FOR UPDATE problem.
        # ---------------------------------------------------------
        account = (
            db.query(PatientAccount)
            .filter(
                PatientAccount.id
                == invoice.patient_account_id
            )
            .with_for_update()
            .first()
        )

        if not account:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Patient account not found for this invoice."
                ),
            )

        # ---------------------------------------------------------
        # 4. Create payment
        # ---------------------------------------------------------
        payment = Payment(
            invoice_id=invoice.id,
            received_by_id=current_user.id,
            amount=amount,
            payment_method=data.payment_method,
            reference_number=reference or None,
        )

        # ---------------------------------------------------------
        # 5. Update invoice
        # ---------------------------------------------------------
        new_paid_amount = round(
            float(invoice.paid_amount) + amount,
            2,
        )

        total_amount = round(
            float(invoice.total_amount),
            2,
        )

        # Protect against floating-point rounding.
        if new_paid_amount >= total_amount:
            new_paid_amount = total_amount
            invoice.status = "PAID"
        else:
            invoice.status = "OPEN"

        invoice.paid_amount = new_paid_amount

        # ---------------------------------------------------------
        # 6. Update patient account balance
        # ---------------------------------------------------------
        account.balance = round(
            float(account.balance) - amount,
            2,
        )

        # ---------------------------------------------------------
        # 7. Persist payment
        # ---------------------------------------------------------
        db.add(payment)

        # ---------------------------------------------------------
        # 8. Patient timeline event
        # ---------------------------------------------------------
        patient_event = PatientEvent(
            patient_id=invoice.patient_id,
            actor_id=current_user.id,
            event_type="PAYMENT_RECORDED",
            title="Payment recorded",
            description=(
                f"{data.payment_method}: ₹{amount:.2f}"
            ),
            source_module="BILLING",
        )

        db.add(patient_event)

        # ---------------------------------------------------------
        # 9. Flush first so payment.id exists before audit.
        # ---------------------------------------------------------
        db.flush()

        # ---------------------------------------------------------
        # 10. Audit log
        # ---------------------------------------------------------
        log_audit(
            db,
            action="PAYMENT_RECORDED",
            entity_type="PAYMENT",
            entity_id=payment.id,
            actor_id=current_user.id,
            actor_email=current_user.email,
            branch_id=invoice.branch_id,
            notes="Cash receipt recorded by billing staff." if data.payment_method == "CASH" else "Billing staff confirmed external settlement.",
        )

        # ---------------------------------------------------------
        # 11. Commit everything atomically
        # ---------------------------------------------------------
        db.commit()

        # ---------------------------------------------------------
        # 12. Return updated payment state
        # ---------------------------------------------------------
        outstanding = round(
            total_amount - new_paid_amount,
            2,
        )

        return {
            "id": payment.id,
            "invoice_id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "invoice_status": invoice.status,
            "payment_amount": amount,
            "paid_amount": new_paid_amount,
            "outstanding_balance": outstanding,
        }

    except HTTPException:
        # Validation exits precede any writes. The request session releases locks on close.
        raise

    except Exception:
        db.rollback()
        raise


@router.get("/dashboard")
def dashboard(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_permission("billing.view")
    ),
):
    if current_user.role == "PATIENT":
        raise HTTPException(403, "Financial overview is available to hospital staff only.")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, "Start date must precede end date.")
    ist = timezone(timedelta(hours=5, minutes=30))

    def midnight(value):
        return datetime.combine(value, time.min, tzinfo=ist).astimezone(timezone.utc).replace(tzinfo=None)

    def date_filter(query, column):
        if start_date:
            query = query.filter(column >= midnight(start_date))
        if end_date:
            query = query.filter(column < midnight(end_date + timedelta(days=1)))
        return query

    invoices = date_filter(db.query(Invoice.id, Invoice.status, Invoice.total_amount, Invoice.paid_amount), Invoice.created_at).all()
    payments = date_filter(db.query(Payment.payment_method, Payment.received_at, Payment.amount)
                           .filter(Payment.status == "COMPLETED"), Payment.received_at).all()
    methods, daily = defaultdict(float), defaultdict(float)
    for payment in payments:
        methods[payment.payment_method] += payment.amount
        day = payment.received_at.replace(tzinfo=timezone.utc).astimezone(ist).date().isoformat()
        daily[day] += payment.amount
    today = datetime.now(ist).date()
    todays_collections = db.query(func.sum(Payment.amount)).filter(
        Payment.status == "COMPLETED", Payment.received_at >= midnight(today),
        Payment.received_at < midnight(today + timedelta(days=1)),
    ).scalar()

    return {
        "invoices": len(invoices),
        "billed": round(sum(row.total_amount for row in invoices if row.status != "CANCELLED"), 2),
        "partially_paid": sum(0 < row.paid_amount < row.total_amount for row in invoices),
        "todays_collections": round(todays_collections or 0, 2),
        "collections_by_method": [{"method": key, "amount": round(value, 2)} for key, value in sorted(methods.items())],
        "daily_collections": [{"date": key, "amount": round(value, 2)} for key, value in sorted(daily.items())],
        "open_invoices": sum(
            1
            for item in invoices
            if item.status in {"OPEN", "PROVISIONAL"}
        ),
        "revenue": round(
            sum(
                float(item.paid_amount or 0)
                for item in invoices
            ),
            2,
        ),
        "outstanding": round(
            sum(
                float(item.total_amount or 0)
                - float(item.paid_amount or 0)
                for item in invoices if item.status != "CANCELLED"
            ),
            2,
        ),
    }
