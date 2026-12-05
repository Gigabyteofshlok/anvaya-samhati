from sqlalchemy.orm import Session
from sqlalchemy import text
from uuid import uuid4
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
import logging

from app.core.config import settings
from app.core.hospital_time import hospital_zone, utc_day_start, utc_naive
from app.models.admission import Admission, BedAllocation
from app.models.audit import AuditLog

from app.models.phase5 import BillingTariff, Invoice, InvoiceItem, PatientAccount

logger = logging.getLogger(__name__)


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def active_tariff(db, branch_id, service_code, occurred_at):
    aware = occurred_at if occurred_at.tzinfo else occurred_at.replace(tzinfo=timezone.utc)
    local_date = aware.astimezone(hospital_zone()).date()
    return db.query(BillingTariff).filter(
        BillingTariff.branch_id == branch_id, BillingTariff.service_code == service_code,
        BillingTariff.approved_at.is_not(None), BillingTariff.retired_at.is_(None),
        BillingTariff.effective_on <= local_date,
    ).order_by(BillingTariff.effective_on.desc(), BillingTariff.approved_at.desc(), BillingTariff.id.desc()).first()


def add_event_charge(
    db: Session, *, patient_id: str, branch_id: str, charge_type: str, description: str,
    amount: float, source_entity_type: str, source_entity_id: str, encounter_id: str | None = None,
    admission_id: str | None = None, quantity: int = 1, tariff=None,
    occurred_at: datetime | None = None,
    separate_invoice: bool = False,
    allocation_id: str | None = None,
    product_id: str | None = None,
) -> Invoice:
    """Append a source-linked charge to a patient's open invoice in the caller transaction."""
    db.execute(text("SELECT pg_advisory_xact_lock(527410281)"))
    existing = db.query(Invoice).join(InvoiceItem).filter(
        InvoiceItem.source_entity_type == source_entity_type,
        InvoiceItem.source_entity_id == source_entity_id,
        InvoiceItem.charge_type == charge_type,
    ).first()
    if existing:
        if existing.patient_id != patient_id:
            raise ValueError("Billing source already belongs to another patient.")
        return existing
    gross = money(tariff.price * quantity if tariff else amount)
    tax = money(gross * tariff.tax_percent / 100) if tariff else Decimal("0")
    snapshot = {
        "occurred_at": occurred_at.isoformat() if occurred_at else None,
        "bed_allocation_id": allocation_id,
        "product_id": product_id,
    } if occurred_at or allocation_id or product_id or tariff else None
    if tariff:
        snapshot.update({
            "tariff_id": tariff.id, "service_code": tariff.service_code, "department": tariff.department,
            "unit": tariff.unit, "price": str(tariff.price), "tax_percent": str(tariff.tax_percent),
            "effective_on": tariff.effective_on.isoformat(), "tax_amount": str(tax),
        })
    account = db.query(PatientAccount).filter(PatientAccount.patient_id == patient_id).first()
    if not account:
        account = PatientAccount(patient_id=patient_id)
        db.add(account)
        db.flush()
    invoice = db.query(Invoice).filter(
        Invoice.patient_id == patient_id, Invoice.status.in_(("OPEN", "PROVISIONAL")), Invoice.branch_id == branch_id,
        Invoice.encounter_id == encounter_id, Invoice.admission_id == admission_id,
        Invoice.finalized_at.is_(None),
    ).with_for_update().first() if not separate_invoice else None
    if not invoice:
        invoice = Invoice(
            invoice_number=f"INV-{uuid4().hex.upper()}", patient_account_id=account.id,
            patient_id=patient_id, branch_id=branch_id, encounter_id=encounter_id, admission_id=admission_id,
            status="CREDIT_NOTE" if separate_invoice else "OPEN",
        )
        db.add(invoice)
        db.flush()
    db.refresh(account, with_for_update=True)
    item = InvoiceItem(
        invoice_id=invoice.id, charge_type=charge_type, description=description,
        source_entity_type=source_entity_type, source_entity_id=source_entity_id,
        quantity=quantity, unit_price=float(tariff.price if tariff else money(gross / quantity)),
        amount=float(gross), tariff_snapshot=snapshot,
    )
    db.add(item)
    invoice.subtotal = float(money(invoice.subtotal or 0) + gross)
    invoice.tax_amount = float(money(invoice.tax_amount or 0) + tax)
    invoice.total_amount = float(money(invoice.subtotal) - money(invoice.discount_amount or 0) + money(invoice.tax_amount))
    account.balance = float(money(account.balance or 0) + gross + tax)
    return invoice


ROOM_TARIFFS = {
    "PRIVATE": ("Private Room", 15000), "DELUXE": ("Deluxe Room", 18000),
    "PRIVATE_PREMIUM": ("Private Premium Room", 25000), "SEMI_PRIVATE": ("Semi-Private", 13000),
    "TWO_SHARING": ("Two-Sharing", 13000), "THREE_SHARING": ("Three-Sharing", 12500),
    "GENERAL": ("General Ward", 8000), "ICU": ("ICU", 20000),
}


def room_tariff_code(bed):
    room = bed.room.room_type.upper().replace("-", "_").replace(" ", "_") if bed.room and bed.room.room_type else ""
    ward = bed.ward.ward_type if bed.ward else ""
    if ward == "ICU" or bed.bed_type in {"ICU", "VENTILATOR"}:
        return "ROOM_ICU"
    category = room if room in ROOM_TARIFFS else ward if ward in {"PRIVATE", "GENERAL"} else None
    return f"ROOM_{category}" if category else None


def begin_allocation(db, admission, bed, at):
    db.add(BedAllocation(admission_id=admission.id, bed_id=bed.id,
                         started_at=at, tariff_code=room_tariff_code(bed)))


def end_allocation(db, admission, at):
    allocation = db.query(BedAllocation).filter_by(admission_id=admission.id, ended_at=None).one_or_none()
    if allocation:
        allocation.ended_at = utc_naive(at) if at.tzinfo else at
    return allocation


def local_day(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(hospital_zone()).date()


def inpatient_days(admission, allocations, now, settling=False):
    """For each billable calendar day select the bed occupied for the longest interval."""
    end = admission.discharged_at or now
    if end.tzinfo:
        end = utc_naive(end)
    first = local_day(admission.admitted_at)
    last = local_day(end)
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        if day == first and not settings.BILL_ADMISSION_DAY:
            continue
        if day == last and (not (admission.discharged_at or settling) or not settings.BILL_DISCHARGE_DAY):
            continue
        lower, upper = utc_day_start(day), min(utc_day_start(day + timedelta(days=1)), end)
        candidate = None
        duration = timedelta()
        for item in allocations:
            overlap = min(item.ended_at or end, upper) - max(item.started_at, lower)
            if overlap > duration:
                candidate, duration = item, overlap
        if candidate:
            yield day, candidate


def accrue_inpatient(db, admission, now=None, settling=False):
    """Post each day once, without changing previously charged tariff snapshots."""
    now = now or datetime.now(timezone.utc)
    allocations = db.query(BedAllocation).filter_by(admission_id=admission.id).order_by(
        BedAllocation.started_at, BedAllocation.id,
    ).all()
    if not allocations:
        return {"posted": 0, "missing": ["Verified bed allocation history is unavailable."]}
    posted, missing = 0, []
    db.execute(text("SELECT pg_advisory_xact_lock(527410281)"))
    for day, allocation in inpatient_days(admission, allocations, now, settling):
        key = str(uuid5(NAMESPACE_URL, f"anvaya-room-day/{admission.id}/{day.isoformat()}"))
        if db.query(InvoiceItem.id).filter_by(source_entity_type="INPATIENT_DAY", source_entity_id=key).first():
            continue
        occurred = utc_day_start(day)
        tariff = active_tariff(db, admission.branch_id, allocation.tariff_code, occurred) if allocation.tariff_code else None
        if not tariff or tariff.unit != "DAY":
            missing.append(f"{day.isoformat()}: no approved daily tariff for {allocation.tariff_code or 'unclassified room'}")
            continue
        add_event_charge(db, patient_id=admission.patient_id, branch_id=admission.branch_id,
                         encounter_id=admission.encounter_id, admission_id=admission.id,
                         charge_type="ROOM", description=f"{tariff.service_code} · {day.isoformat()}",
                         amount=0, source_entity_type="INPATIENT_DAY", source_entity_id=key, tariff=tariff,
                         occurred_at=occurred, allocation_id=allocation.id)
        db.flush()
        posted += 1
    return {"posted": posted, "missing": missing}


def accrue_active_stays():
    """Run the scheduled billing pass against persisted, active stays only."""
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        ids = [row.id for row in db.query(Admission.id).join(BedAllocation).filter(
            Admission.status == "ACTIVE",
        ).distinct()]
    for admission_id in ids:
        try:
            with SessionLocal.begin() as db:
                admission = db.query(Admission).filter_by(id=admission_id, status="ACTIVE").with_for_update(skip_locked=True).first()
                if not admission:
                    continue
                report = accrue_inpatient(db, admission)
                if report["posted"]:
                    db.add(AuditLog(action="INPATIENT_DAILY_CHARGES_POSTED", entity_type="ADMISSION",
                                    entity_id=admission.id, branch_id=admission.branch_id, new_state_json=report,
                                    notes="Scheduled inpatient accrual"))
        except Exception:
            logger.exception("Scheduled billing accrual failed for admission %s", admission_id)
