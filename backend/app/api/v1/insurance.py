from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from pydantic import BaseModel, Field
from typing import Literal

from app.api.deps import assert_patient_scope, require_permission
from app.core.database import get_db
from app.models.clinical import PatientEvent
from app.models.identity import User
from app.models.admission import Admission
from app.models.phase5 import Invoice
from app.models.patient import Patient
from app.models.phase6 import InsuranceClaim, InsuranceClaimItem, InsurancePolicy, InsuranceProvider, PreAuthorization
from app.schemas.phase6 import ClaimCreate, PolicyCreate, PreAuthorizationCreate, ProviderCreate, StatusDecision
from app.services.audit_service import log_audit
from app.services.billing_service import money
from app.services.insurance_coverage import COMMITTED_CLAIMS, estimate_coverage, remaining_coverage

router = APIRouter(prefix="/insurance", tags=["Insurance / TPA"])
TERMINAL = {"SETTLED", "CANCELLED", "REJECTED"}


def policy_out(row: InsurancePolicy) -> dict:
    return {"id": row.id, "patient_id": row.patient_id, "patient_name": f"{row.patient.first_name} {row.patient.last_name}", "provider": row.provider.name, "policy_number": row.policy_number, "member_id": row.member_id, "coverage_amount": row.coverage_amount, "valid_from": row.valid_from, "valid_to": row.valid_to, "status": row.status}


def claim_out(row: InsuranceClaim) -> dict:
    return {"id": row.id, "claim_number": row.claim_number, "patient_id": row.patient_id, "patient_name": f"{row.patient.first_name} {row.patient.last_name}", "policy_number": row.policy.policy_number, "invoice_id": row.invoice_id, "status": row.status, "submitted_amount": row.submitted_amount, "approved_amount": row.approved_amount, "rejected_amount": row.rejected_amount, "items": [{"id": item.id, "description": item.description, "claimed_amount": item.claimed_amount, "approved_amount": item.approved_amount, "rejected_amount": item.rejected_amount} for item in row.items]}


@router.get("/providers")
def providers(db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.view"))):
    return db.query(InsuranceProvider).filter(InsuranceProvider.is_active.is_(True)).order_by(InsuranceProvider.name).all()


@router.post("/providers", status_code=status.HTTP_201_CREATED)
def create_provider(data: ProviderCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.manage"))):
    if db.query(InsuranceProvider).filter((InsuranceProvider.code == data.code) | (InsuranceProvider.name == data.name)).first(): raise HTTPException(409, "Insurance provider already exists.")
    row = InsuranceProvider(**data.model_dump()); db.add(row); db.flush(); log_audit(db, action="INSURANCE_PROVIDER_CREATED", entity_type="INSURANCE_PROVIDER", entity_id=row.id, actor_id=current_user.id, actor_email=current_user.email); db.commit(); return row


@router.get("/policies")
def policies(patient_id: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.view"))):
    query = db.query(InsurancePolicy).options(joinedload(InsurancePolicy.patient), joinedload(InsurancePolicy.provider))
    if patient_id:
        assert_patient_scope(db, current_user, patient_id); query = query.filter(InsurancePolicy.patient_id == patient_id)
    elif current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink
        link = db.query(PatientPortalLink).filter(PatientPortalLink.user_id == current_user.id).first()
        if not link: return []
        query = query.filter(InsurancePolicy.patient_id == link.patient_id)
    return [{**policy_out(row), "available_balance": remaining_coverage(db, row),
             "rules_configured": row.coverage_rules is not None}
            for row in query.order_by(InsurancePolicy.created_at.desc()).all()]


@router.post("/policies", status_code=status.HTTP_201_CREATED)
def create_policy(data: PolicyCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.manage"))):
    if data.valid_to < data.valid_from: raise HTTPException(422, "Policy expiry must follow policy start.")
    if not db.get(Patient, data.patient_id) or not db.query(InsuranceProvider).filter_by(id=data.provider_id, is_active=True).first():
        raise HTTPException(404, "Patient or active insurer not found.")
    assert_patient_scope(db, current_user, data.patient_id)
    if db.query(InsurancePolicy).filter(InsurancePolicy.policy_number == data.policy_number).first(): raise HTTPException(409, "Policy number already exists.")
    if data.coverage_rules and any(not 0 <= value < float("inf") for value in data.coverage_rules.service_limits.values()):
        raise HTTPException(422, "Service limits must be finite and nonnegative.")
    row = InsurancePolicy(**data.model_dump()); db.add(row); db.flush(); db.add(PatientEvent(patient_id=row.patient_id, actor_id=current_user.id, event_type="INSURANCE_POLICY_ADDED", title="Insurance policy added", description=row.policy_number, source_module="INSURANCE")); log_audit(db, action="INSURANCE_POLICY_CREATED", entity_type="INSURANCE_POLICY", entity_id=row.id, actor_id=current_user.id, actor_email=current_user.email); db.commit(); return policy_out(db.query(InsurancePolicy).options(joinedload(InsurancePolicy.patient), joinedload(InsurancePolicy.provider)).filter(InsurancePolicy.id == row.id).one())


@router.post("/preauthorizations", status_code=status.HTTP_201_CREATED)
def create_preauth(data: PreAuthorizationCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.manage"))):
    policy = db.get(InsurancePolicy, data.policy_id)
    if not policy or policy.patient_id != data.patient_id: raise HTTPException(422, "Policy must belong to the selected patient.")
    if data.admission_id:
        admission = db.get(Admission, data.admission_id)
        if not admission or admission.patient_id != policy.patient_id:
            raise HTTPException(422, "Admission must belong to the selected patient.")
    row = PreAuthorization(request_number=f"PA-{db.query(PreAuthorization).count() + 1:06d}", requested_by_id=current_user.id, **data.model_dump()); db.add(row); db.flush(); db.add(PatientEvent(patient_id=row.patient_id, actor_id=current_user.id, event_type="PREAUTHORIZATION_REQUESTED", title="Preauthorization requested", description=row.request_number, source_module="INSURANCE")); log_audit(db, action="PREAUTH_CREATED", entity_type="PREAUTHORIZATION", entity_id=row.id, actor_id=current_user.id, actor_email=current_user.email); db.commit(); return {"id": row.id, "request_number": row.request_number, "status": row.status}


class PreauthorizationDecision(BaseModel):
    status: Literal["SUBMITTED", "APPROVED", "REJECTED"]
    approved_amount: float = Field(default=0, ge=0, allow_inf_nan=False)
    reference: str = Field(min_length=3, max_length=250)


@router.get("/preauthorizations")
def list_preauthorizations(patient_id: str, db: Session = Depends(get_db),
                           user: User = Depends(require_permission("insurance.view"))):
    assert_patient_scope(db, user, patient_id)
    return [{"id": row.id, "number": row.request_number, "status": row.status, "policy_id": row.policy_id,
             "admission_id": row.admission_id, "requested": row.requested_amount, "approved": row.approved_amount}
            for row in db.query(PreAuthorization).filter_by(patient_id=patient_id).order_by(PreAuthorization.created_at.desc())]


@router.post("/preauthorizations/{request_id}/decision")
def decide_preauthorization(request_id: str, data: PreauthorizationDecision, db: Session = Depends(get_db),
                            user: User = Depends(require_permission("insurance.manage"))):
    row = db.query(PreAuthorization).filter_by(id=request_id).with_for_update().first()
    if not row:
        raise HTTPException(404, "Preauthorization not found.")
    assert_patient_scope(db, user, row.patient_id)
    states = {"DRAFT": {"SUBMITTED"}, "SUBMITTED": {"APPROVED", "REJECTED"}}
    if data.status not in states.get(row.status, set()):
        raise HTTPException(409, "Invalid preauthorization transition.")
    policy = db.query(InsurancePolicy).filter_by(id=row.policy_id).with_for_update().one()
    if data.status == "APPROVED" and not 0 < money(data.approved_amount) <= min(money(row.requested_amount), remaining_coverage(db, policy)):
        raise HTTPException(422, "Approval exceeds the request or policy balance.")
    if data.status != "APPROVED" and data.approved_amount:
        raise HTTPException(422, "Only an approval can specify an approved amount.")
    previous = row.status
    row.status, row.approved_amount, row.reviewed_by_id = data.status, data.approved_amount, user.id
    row.reviewed_at = datetime.now(timezone.utc)
    log_audit(db, action="PREAUTHORIZATION_DECISION", entity_type="PREAUTHORIZATION", entity_id=row.id,
              actor_id=user.id, old_state={"status": previous},
              new_state={"status": row.status, "approved_amount": row.approved_amount, "external_reference": data.reference})
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/claims", status_code=status.HTTP_201_CREATED)
def create_claim(data: ClaimCreate, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.manage"))):
    policy = db.get(InsurancePolicy, data.policy_id)
    if not policy or policy.patient_id != data.patient_id: raise HTTPException(422, "Policy must belong to the selected patient.")
    if data.invoice_id:
        invoice = db.get(Invoice, data.invoice_id)
        if not invoice or invoice.patient_id != policy.patient_id or (data.admission_id and data.admission_id != invoice.admission_id):
            raise HTTPException(422, "Invoice and admission must match the selected patient.")
    row = InsuranceClaim(claim_number=f"CLM-{db.query(InsuranceClaim).count() + 1:06d}", created_by_id=current_user.id, policy_id=data.policy_id, patient_id=data.patient_id, invoice_id=data.invoice_id, admission_id=data.admission_id, submitted_amount=sum(item.claimed_amount for item in data.items))
    db.add(row); db.flush()
    for item in data.items: db.add(InsuranceClaimItem(claim_id=row.id, **item.model_dump()))
    db.add(PatientEvent(patient_id=row.patient_id, actor_id=current_user.id, event_type="INSURANCE_CLAIM_CREATED", title="Insurance claim created", description=row.claim_number, source_module="INSURANCE")); log_audit(db, action="INSURANCE_CLAIM_CREATED", entity_type="INSURANCE_CLAIM", entity_id=row.id, actor_id=current_user.id, actor_email=current_user.email); db.commit()
    return claim_out(db.query(InsuranceClaim).options(joinedload(InsuranceClaim.patient), joinedload(InsuranceClaim.policy), joinedload(InsuranceClaim.items)).filter(InsuranceClaim.id == row.id).one())


@router.get("/claims")
def claims(patient_id: str | None = None, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.view"))):
    query = db.query(InsuranceClaim).options(joinedload(InsuranceClaim.patient), joinedload(InsuranceClaim.policy), joinedload(InsuranceClaim.items))
    if patient_id:
        assert_patient_scope(db, current_user, patient_id); query = query.filter(InsuranceClaim.patient_id == patient_id)
    elif current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink
        link = db.query(PatientPortalLink).filter(PatientPortalLink.user_id == current_user.id).first()
        if not link: return []
        query = query.filter(InsuranceClaim.patient_id == link.patient_id)
    return [claim_out(row) for row in query.order_by(InsuranceClaim.created_at.desc()).all()]


@router.get("/claims/{claim_id}")
def claim(claim_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.view"))):
    row = db.query(InsuranceClaim).options(joinedload(InsuranceClaim.patient), joinedload(InsuranceClaim.policy), joinedload(InsuranceClaim.items)).filter(InsuranceClaim.id == claim_id).first()
    if not row: raise HTTPException(404, "Claim not found.")
    assert_patient_scope(db, current_user, row.patient_id); return claim_out(row)


@router.get("/claims/{claim_id}/document")
def claim_document(claim_id: str, db: Session = Depends(get_db),
                   current_user: User = Depends(require_permission("insurance.view"))):
    from app.services.morya_documents import report_response

    row = db.get(InsuranceClaim, claim_id)
    if not row:
        raise HTTPException(404, "Claim not found.")
    assert_patient_scope(db, current_user, row.patient_id)
    patient = row.patient
    return report_response("Insurance / TPA claim statement", "insurance-statement",
                           f"{patient.first_name} {patient.last_name}", patient.patient_id, [
        ("Claim reference", row.claim_number), ("Status", row.status),
        ("Submitted amount (INR)", row.submitted_amount), ("Approved amount (INR)", row.approved_amount),
        ("Rejected amount (INR)", row.rejected_amount),
    ])


@router.post("/claims/{claim_id}/decision")
def decide_claim(claim_id: str, data: StatusDecision, db: Session = Depends(get_db), current_user: User = Depends(require_permission("insurance.manage"))):
    row = db.query(InsuranceClaim).filter(InsuranceClaim.id == claim_id).with_for_update().first()
    if not row: raise HTTPException(404, "Claim not found.")
    assert_patient_scope(db, current_user, row.patient_id)
    allowed = {"SUBMITTED", "UNDER_REVIEW", "APPROVED", "PARTIALLY_APPROVED", "REJECTED", "SETTLED", "CANCELLED"}
    if data.status not in allowed: raise HTTPException(422, "Invalid claim status.")
    if row.status in TERMINAL:
        raise HTTPException(409, "Terminal claim decisions require a separate adjustment workflow.")
    if data.approved_amount + data.rejected_amount > row.submitted_amount:
        raise HTTPException(422, "Claim decision exceeds the submitted amount.")
    if data.status == "SETTLED" and row.status not in {"APPROVED", "PARTIALLY_APPROVED"}:
        raise HTTPException(409, "An approved claim is required before settlement.")
    if data.status == "SETTLED" and data.approved_amount != row.approved_amount:
        raise HTTPException(422, "Settlement must preserve the approved amount.")
    before = {"status": row.status, "approved_amount": row.approved_amount, "rejected_amount": row.rejected_amount}
    if data.status in COMMITTED_CLAIMS:
        policy = db.query(InsurancePolicy).filter_by(id=row.policy_id).with_for_update().one()
        approved = money(data.approved_amount)
        if approved > remaining_coverage(db, policy, row.id):
            raise HTTPException(409, "Insufficient remaining policy coverage.")
        if row.invoice_id:
            linked = db.query(Invoice).filter_by(id=row.invoice_id).with_for_update().one()
            other_approvals = db.query(func.coalesce(func.sum(InsuranceClaim.approved_amount), 0)).filter(
                InsuranceClaim.id != row.id, InsuranceClaim.invoice_id == linked.id, InsuranceClaim.status.in_(COMMITTED_CLAIMS),
            ).scalar()
            if approved + money(other_approvals) > money(linked.total_amount):
                raise HTTPException(409, "Existing approvals and this decision exceed the invoice total.")
        if row.invoice_id and policy.coverage_rules and data.status != "SETTLED":
            quote = estimate_coverage(db, db.get(Invoice, row.invoice_id), policy, row.id)
            if quote["status"] == "PREAUTHORIZATION_PENDING" or approved > quote["potential_insurer"]:
                raise HTTPException(409, "Preauthorization or policy limits prevent this approval.")
    elif data.approved_amount:
        raise HTTPException(422, "Only an approval or settlement can carry an approved amount.")
    row.status, row.approved_amount, row.rejected_amount, row.reviewed_by_id = data.status, data.approved_amount, data.rejected_amount, current_user.id
    db.add(PatientEvent(patient_id=row.patient_id, actor_id=current_user.id, event_type="INSURANCE_CLAIM_STATUS_CHANGED", title="Insurance claim updated", description=f"{row.claim_number}: {data.status}", source_module="INSURANCE"))
    log_audit(db, action="INSURANCE_CLAIM_DECISION", entity_type="INSURANCE_CLAIM", entity_id=row.id,
              actor_id=current_user.id, actor_email=current_user.email, old_state=before,
              new_state={"status": data.status, "approved_amount": data.approved_amount, "rejected_amount": data.rejected_amount})
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/invoices/{invoice_id}/coverage")
def invoice_coverage(invoice_id: str, db: Session = Depends(get_db),
                     user: User = Depends(require_permission("billing.view"))):
    invoice = db.query(Invoice).options(joinedload(Invoice.items), joinedload(Invoice.payments)).filter_by(id=invoice_id).first()
    if not invoice:
        raise HTTPException(404, "Invoice not found.")
    assert_patient_scope(db, user, invoice.patient_id)
    policies = db.query(InsurancePolicy).filter_by(patient_id=invoice.patient_id).order_by(
        InsurancePolicy.created_at.desc(), InsurancePolicy.id,
    ).all()
    claims = db.query(InsuranceClaim).filter_by(invoice_id=invoice.id).all()
    approved = sum(money(row.approved_amount) for row in claims if row.status in COMMITTED_CLAIMS)
    insurer_paid = sum(money(row.amount) for row in invoice.payments if row.payment_method == "INSURANCE" and row.status == "COMPLETED")
    patient_paid = max(0, money(invoice.paid_amount) - insurer_paid)
    patient_share = max(0, money(invoice.total_amount) - max(approved, insurer_paid))
    return {"estimates": [{"policy_number": policy.policy_number, "provider": policy.provider.name,
                           **estimate_coverage(db, invoice, policy)}
                          for policy in policies],
            "claims": [{"number": row.claim_number, "status": row.status, "approved": row.approved_amount} for row in claims],
            "approved_insurer_amount": approved, "gross": invoice.total_amount,
            "patient_responsibility": patient_share, "patient_remaining": max(0, patient_share - patient_paid),
            "outstanding": max(0, money(invoice.total_amount) - money(invoice.paid_amount))}
