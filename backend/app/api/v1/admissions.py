from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc, or_
from app.core.database import get_db
from app.models.admission import Admission
from app.models.bed import Bed, BedStatus
from app.models.clinical import PatientEvent
from app.models.patient import Patient
from app.models.identity import User
from app.schemas.admission import AdmissionCreate, AdmissionOut, AdmissionDischarge
from app.api.deps import assert_patient_scope, get_current_user, require_permission
from app.services.admission_service import create_admission_transactional, discharge_admission_transactional
from app.services.bed_state_machine import BedStateMachine
from app.services.billing_service import begin_allocation, end_allocation

router = APIRouter(prefix="/admissions", tags=["Admissions"])


class BedTransfer(BaseModel):
    bed_id: str


@router.post("/{admission_id}/bed", response_model=AdmissionOut)
def transfer_admission_bed(admission_id: str, data: BedTransfer, db: Session = Depends(get_db),
                           user: User = Depends(require_permission("bed.assign"))):
    admission = db.query(Admission).filter_by(id=admission_id).with_for_update().first()
    if not admission or admission.status != "ACTIVE":
        raise HTTPException(409, "An active admission is required.")
    assert_patient_scope(db, user, admission.patient_id)
    previous = admission.assigned_bed_id
    if previous == data.bed_id:
        return build_admission_out(admission)
    beds = {bed.id: bed for bed in db.query(Bed).filter(Bed.id.in_([previous, data.bed_id])).order_by(Bed.id).with_for_update()}
    target = beds.get(data.bed_id)
    if not target or target.branch_id != admission.branch_id or target.status != "AVAILABLE" or target.current_admission_id:
        raise HTTPException(409, "Choose an available bed in the admission branch.")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if previous:
        old_bed = beds[previous]
        if old_bed.status != "OCCUPIED" or old_bed.current_admission_id != admission.id:
            raise HTTPException(409, "The current bed assignment requires reconciliation.")
        end_allocation(db, admission, now)
        db.flush()
        BedStateMachine.transition_bed(db, old_bed, BedStatus.CLEANING.value, user, "Bed transfer")
        old_bed.current_admission_id = None
    BedStateMachine.transition_bed(db, target, BedStatus.OCCUPIED.value, user, "Bed assignment")
    target.current_admission_id = admission.id
    admission.assigned_bed_id = target.id
    begin_allocation(db, admission, target, now)
    db.add(PatientEvent(patient_id=admission.patient_id, encounter_id=admission.encounter_id, actor_id=user.id,
                        event_type="BED_TRANSFERRED" if previous else "BED_ASSIGNED",
                        title=f"Bed assigned: {target.bed_number}", source_module="BED_MANAGEMENT",
                        metadata_json={"previous_bed_id": previous, "bed_id": target.id}))
    db.commit()
    return build_admission_out(admission)

def build_admission_out(adm: Admission) -> AdmissionOut:
    return AdmissionOut(
        id=adm.id,
        admission_number=adm.admission_number,
        encounter_id=adm.encounter_id,
        patient_id=adm.patient_id,
        branch_id=adm.branch_id,
        department_id=adm.department_id,
        attending_doctor_id=adm.attending_doctor_id,
        assigned_bed_id=adm.assigned_bed_id,
        admission_type=adm.admission_type,
        status=adm.status,
        reason=adm.reason,
        diagnosis_notes=adm.diagnosis_notes,
        admitted_at=adm.admitted_at,
        discharged_at=adm.discharged_at,
        admitted_by=adm.admitted_by,
        created_at=adm.created_at,
        patient_name=f"{adm.patient.first_name} {adm.patient.last_name}" if adm.patient else None,
        patient_code=adm.patient.patient_id if adm.patient else None,
        doctor_name=adm.attending_doctor.full_name if adm.attending_doctor else None,
        bed_number=adm.bed.bed_number if adm.bed else None,
        ward_name=adm.bed.ward.name if adm.bed and adm.bed.ward else None,
        branch_name=adm.branch.name if adm.branch else None
    )

@router.get("", response_model=List[AdmissionOut])
def get_admissions(
    branch_id: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    doctor_id: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admission.view"))
):
    query = db.query(Admission).options(
        joinedload(Admission.patient),
        joinedload(Admission.attending_doctor),
        joinedload(Admission.branch),
        joinedload(Admission.bed).joinedload(Bed.ward)
    )

    if current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink
        link = db.query(PatientPortalLink).filter(PatientPortalLink.user_id == current_user.id).first()
        if not link:
            return []
        query = query.filter(Admission.patient_id == link.patient_id)

    if branch_id:
        query = query.filter(Admission.branch_id == branch_id)
    if status_filter:
        query = query.filter(Admission.status == status_filter)
    if doctor_id:
        query = query.filter(Admission.attending_doctor_id == doctor_id)
    if q:
        search = f"%{q.strip()}%"
        query = query.join(Patient).filter(
            or_(
                Admission.admission_number.ilike(search),
                Patient.patient_id.ilike(search),
                Patient.first_name.ilike(search),
                Patient.last_name.ilike(search)
            )
        )

    admissions = query.order_by(desc(Admission.admitted_at)).offset(offset).limit(limit).all()
    return [build_admission_out(a) for a in admissions]

@router.post("", response_model=AdmissionOut)
def create_admission(
    admission_in: AdmissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admission.create"))
):
    admission = create_admission_transactional(db, admission_in, current_user)
    # Reload with relationships
    admission = db.query(Admission).filter(Admission.id == admission.id).options(
        joinedload(Admission.patient),
        joinedload(Admission.attending_doctor),
        joinedload(Admission.branch),
        joinedload(Admission.bed).joinedload(Bed.ward)
    ).first()
    return build_admission_out(admission)

@router.get("/{admission_id}", response_model=AdmissionOut)
def get_admission(
    admission_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admission.view"))
):
    adm = db.query(Admission).filter(Admission.id == admission_id).options(
        joinedload(Admission.patient),
        joinedload(Admission.attending_doctor),
        joinedload(Admission.branch),
        joinedload(Admission.bed).joinedload(Bed.ward)
    ).first()
    if not adm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admission not found.")
    assert_patient_scope(db, current_user, adm.patient_id)
    return build_admission_out(adm)

@router.post("/{admission_id}/discharge", response_model=AdmissionOut)
def discharge_admission(
    admission_id: str,
    discharge_in: AdmissionDischarge,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("admission.discharge"))
):
    adm = discharge_admission_transactional(db, admission_id, discharge_in, current_user)
    adm = db.query(Admission).filter(Admission.id == adm.id).options(
        joinedload(Admission.patient),
        joinedload(Admission.attending_doctor),
        joinedload(Admission.branch),
        joinedload(Admission.bed).joinedload(Bed.ward)
    ).first()
    return build_admission_out(adm)
