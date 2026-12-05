"""ANVAYA SAṂHATI — Doctor Directory & PostgreSQL-Backed Appointment Scheduling API."""
from __future__ import annotations

from calendar import day_name
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import assert_patient_scope, require_permission
from app.core.config import settings
from app.core.database import get_db
from app.core.hospital_time import hospital_zone
from app.models.clinical import PatientEvent
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.patient import Patient
from app.models.platform_ops import Appointment
from app.services.audit_service import log_audit

router = APIRouter(prefix="/appointments", tags=["Doctor Directory & Appointments"])


class AppointmentCreateInput(BaseModel):
    patient_id: str
    doctor_id: str
    scheduled_time: datetime
    duration_minutes: int = Field(default=30, ge=15, le=120)
    reason: str = Field(..., min_length=3, max_length=500)
    appointment_type: Literal["CONSULTATION", "FOLLOW_UP", "PROCEDURE"] = "CONSULTATION"
    branch_id: Optional[str] = None
    notes: Optional[str] = None


class AppointmentStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(SCHEDULED|CONFIRMED|CHECKED_IN|IN_PROGRESS|COMPLETED|CANCELLED)$")


class AppointmentReschedule(BaseModel):
    scheduled_time: datetime


def working_slots(day):
    zone = hospital_zone()
    if day.weekday() not in settings.CLINIC_WORKDAYS:
        return []
    start = datetime.combine(day, time.fromisoformat(settings.CLINIC_OPEN_TIME))
    end = datetime.combine(day, time.fromisoformat(settings.CLINIC_CLOSE_TIME))
    length = timedelta(minutes=settings.CLINIC_SLOT_MINUTES)
    if length <= timedelta():
        raise RuntimeError("Clinic slot duration must be positive.")
    now = datetime.now(zone).replace(tzinfo=None)
    return [start + i * length for i in range((end - start) // length) if start + i * length > now]


def available_slots(db, doctor_id, day, exclude_id=None):
    options = working_slots(day)
    if not options:
        return []
    span = timedelta(minutes=settings.CLINIC_SLOT_MINUTES)
    appointments = db.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.scheduled_time >= options[0] - timedelta(minutes=120),
        Appointment.scheduled_time < options[-1] + span,
        Appointment.status != "CANCELLED",
    )
    if exclude_id:
        appointments = appointments.filter(Appointment.id != exclude_id)
    busy = [(row.scheduled_time, row.scheduled_time + timedelta(minutes=row.duration_minutes)) for row in appointments]
    return [slot for slot in options if all(end <= slot or start >= slot + span for start, end in busy)]


def validate_slot(db, doctor, scheduled_time, exclude_id=None):
    if not doctor.is_active or not doctor.branch_id:
        raise HTTPException(409, "This doctor is unavailable for booking.")
    slot = scheduled_time
    if slot.tzinfo:
        slot = slot.astimezone(hospital_zone()).replace(tzinfo=None)
    if slot not in working_slots(slot.date()):
        raise HTTPException(422, "Select a future clinic slot within working hours.")
    if slot not in available_slots(db, doctor.id, slot.date(), exclude_id):
        raise HTTPException(409, "This doctor already has an appointment overlapping that slot.")
    return slot


def validate_patient_slot(db, patient_id, slot, exclude_id=None):
    db.query(Patient.id).filter_by(id=patient_id).with_for_update().one()
    span = timedelta(minutes=settings.CLINIC_SLOT_MINUTES)
    query = db.query(Appointment).filter(
        Appointment.patient_id == patient_id, Appointment.status != "CANCELLED",
        Appointment.scheduled_time < slot + span,
        Appointment.scheduled_time >= slot - timedelta(minutes=120),
    )
    if exclude_id:
        query = query.filter(Appointment.id != exclude_id)
    if any(row.scheduled_time + timedelta(minutes=row.duration_minutes) > slot for row in query):
        raise HTTPException(409, "The patient already has an appointment overlapping that time.")


def _ser_appt(a: Appointment) -> Dict[str, Any]:
    return {
        "id": a.id,
        "patient_id": a.patient_id,
        "patient_code": a.patient.patient_id if a.patient else None,
        "patient_name": f"{a.patient.first_name} {a.patient.last_name}" if a.patient else "Patient",
        "doctor_id": a.doctor_id,
        "doctor_name": a.doctor.full_name if a.doctor else "Attending Physician",
        "specialization": a.doctor.specialization if a.doctor else None,
        "branch_id": a.branch_id,
        "scheduled_time": a.scheduled_time.replace(tzinfo=hospital_zone()).isoformat(),
        "duration_minutes": a.duration_minutes,
        "reason": a.reason,
        "appointment_type": a.appointment_type,
        "encounter_id": a.encounter_id,
        "status": a.status,
        "notes": a.notes,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/doctors")
def get_doctors_directory(
    department: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("appointment.view")),
) -> List[Dict[str, Any]]:
    """Returns real physicians from the PostgreSQL users table."""
    doctors = (
        db.query(User)
        .options(joinedload(User.branch))
        .filter(User.role == "DOCTOR", User.is_active == True)
        .order_by(User.full_name)
        .all()
    )
    from app.services.billing_service import active_tariff
    fees = {branch: active_tariff(db, branch, "OPD_CONSULTATION", datetime.now(timezone.utc))
            for branch in {doctor.branch_id for doctor in doctors if doctor.branch_id}}
    rows = []
    zone = hospital_zone()
    today = datetime.now(zone).date()
    for d in doctors:
        spec = d.specialization or "Specialization unrecorded"
        if department and department.lower() not in spec.lower():
            continue
        bookable = bool(d.branch and d.branch.is_active)
        next_slots = []
        if bookable:
            for offset in range(8):
                next_slots = available_slots(db, d.id, today + timedelta(days=offset))[:3]
                if next_slots:
                    break
        rows.append({
            "id": d.id,
            "full_name": d.full_name,
            "email": d.email,
            "specialization": spec,
            "department": None,
            "branch_id": d.branch_id,
            "branch_name": d.branch.name if d.branch else None,
            "license_number": d.license_number,
            "available_days": [day_name[i] for i in settings.CLINIC_WORKDAYS],
            "available_hours": f"{settings.CLINIC_OPEN_TIME} – {settings.CLINIC_CLOSE_TIME}",
            "duration_minutes": settings.CLINIC_SLOT_MINUTES,
            "bookable": bookable,
            "next_slots": [slot.replace(tzinfo=zone).isoformat() for slot in next_slots],
            "consultation_fee": float(fees[d.branch_id].price) if fees.get(d.branch_id) else None,
        })
    return rows


@router.get("/doctors/{doctor_id}/slots")
def doctor_slots(doctor_id: str, day: date, db: Session = Depends(get_db),
                 user: User = Depends(require_permission("appointment.view"))):
    doctor = db.query(User).filter_by(id=doctor_id, role="DOCTOR", is_active=True).first()
    if not doctor or not doctor.branch or not doctor.branch.is_active:
        raise HTTPException(404, "Bookable doctor not found.")
    return {"duration_minutes": settings.CLINIC_SLOT_MINUTES, "branch_id": doctor.branch_id,
            "slots": [slot.replace(tzinfo=hospital_zone()).isoformat() for slot in available_slots(db, doctor.id, day)]}


@router.get("")
def list_appointments(
    doctor_id: Optional[str] = None,
    patient_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("appointment.view")),
) -> List[Dict[str, Any]]:
    q = db.query(Appointment).options(joinedload(Appointment.patient), joinedload(Appointment.doctor))
    if current_user.role == "PATIENT":
        from app.models.phase6 import PatientPortalLink
        link = db.query(PatientPortalLink).filter(PatientPortalLink.user_id == current_user.id).first()
        if not link:
            return []
        q = q.filter(Appointment.patient_id == link.patient_id)
    if doctor_id:
        q = q.filter(Appointment.doctor_id == doctor_id)
    if patient_id:
        assert_patient_scope(db, current_user, patient_id)
        q = q.filter(Appointment.patient_id == patient_id)
    if status_filter:
        q = q.filter(Appointment.status == status_filter.upper())
    rows = q.order_by(desc(Appointment.scheduled_time)).limit(100).all()
    return [_ser_appt(r) for r in rows]


@router.post("")
def book_appointment(
    payload: AppointmentCreateInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("appointment.manage")),
) -> Dict[str, Any]:
    patient = db.query(Patient).filter((Patient.id == payload.patient_id) | (Patient.patient_id == payload.patient_id)).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    assert_patient_scope(db, current_user, patient.id)

    doctor = db.query(User).filter(User.id == payload.doctor_id, User.role == "DOCTOR").with_for_update().first()
    if not doctor:
        raise HTTPException(status_code=404, detail="Doctor not found.")

    if not doctor.branch or not doctor.branch.is_active or payload.branch_id not in (None, doctor.branch_id):
        raise HTTPException(422, "Choose the doctor's configured clinic branch.")
    if payload.duration_minutes != settings.CLINIC_SLOT_MINUTES or len(payload.reason.strip()) < 3:
        raise HTTPException(422, "Use the published slot duration and enter a consultation reason.")
    naive_slot = validate_slot(db, doctor, payload.scheduled_time)
    validate_patient_slot(db, patient.id, naive_slot)

    appt = Appointment(
        patient_id=patient.id,
        doctor_id=doctor.id,
        branch_id=doctor.branch_id,
        scheduled_time=naive_slot,
        duration_minutes=payload.duration_minutes,
        reason=payload.reason.strip(),
        appointment_type=payload.appointment_type,
        status="CONFIRMED",
        notes=payload.notes,
        created_by_id=current_user.id,
    )
    db.add(appt)
    db.flush()
    db.add(PatientEvent(
        patient_id=patient.id,
        actor_id=current_user.id,
        event_type="APPOINTMENT_BOOKED",
        title=f"Appointment Booked: {doctor.full_name}",
        description=f"{payload.reason} at {naive_slot.isoformat()}",
        source_module="APPOINTMENTS",
    ))
    log_audit(
        db,
        action="APPOINTMENT_CREATE",
        entity_type="APPOINTMENT",
        entity_id=appt.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        branch_id=appt.branch_id,
    )
    db.commit()
    db.refresh(appt)
    return _ser_appt(appt)


@router.patch("/{appointment_id}/schedule")
def reschedule(appointment_id: str, payload: AppointmentReschedule, db: Session = Depends(get_db),
               user: User = Depends(require_permission("appointment.manage"))):
    appointment = db.get(Appointment, appointment_id)
    if not appointment:
        raise HTTPException(404, "Appointment not found.")
    doctor = db.query(User).filter_by(id=appointment.doctor_id).with_for_update().one()
    db.refresh(appointment, with_for_update=True)
    assert_patient_scope(db, user, appointment.patient_id)
    if appointment.status not in {"SCHEDULED", "CONFIRMED"}:
        raise HTTPException(409, "Only pending appointments can be rescheduled.")
    old_slot = appointment.scheduled_time.isoformat()
    slot = validate_slot(db, doctor, payload.scheduled_time, appointment.id)
    validate_patient_slot(db, appointment.patient_id, slot, appointment.id)
    appointment.scheduled_time = slot
    appointment.duration_minutes = settings.CLINIC_SLOT_MINUTES
    log_audit(db, action="APPOINTMENT_RESCHEDULED", entity_type="APPOINTMENT", entity_id=appointment.id,
              actor_id=user.id, branch_id=appointment.branch_id, old_state={"scheduled_time": old_slot},
              new_state={"scheduled_time": appointment.scheduled_time.isoformat()})
    db.commit()
    return _ser_appt(appointment)


@router.patch("/{appointment_id}/status")
def update_appointment_status(
    appointment_id: str,
    payload: AppointmentStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("appointment.manage")),
) -> Dict[str, Any]:
    appt = (
        db.query(Appointment)
        .filter(Appointment.id == appointment_id)
        .with_for_update()
        .first()
    )
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    assert_patient_scope(db, current_user, appt.patient_id)
    transitions = {
        "SCHEDULED": {"CONFIRMED", "CHECKED_IN", "CANCELLED"},
        "CONFIRMED": {"CHECKED_IN", "CANCELLED"},
        "CHECKED_IN": {"IN_PROGRESS", "COMPLETED"},
        "IN_PROGRESS": {"COMPLETED"},
    }
    if payload.status == appt.status:
        return _ser_appt(appt)
    if payload.status not in transitions.get(appt.status, set()):
        raise HTTPException(409, "Invalid appointment status transition.")
    previous = appt.status
    if payload.status == "CHECKED_IN" and not appt.encounter_id:
        encounter = Encounter(patient_id=appt.patient_id, branch_id=appt.branch_id, department_id=appt.department_id,
                              attending_doctor_id=appt.doctor_id, encounter_type="OPD", reason=appt.reason)
        db.add(encounter)
        db.flush()
        appt.encounter_id = encounter.id
    if payload.status == "COMPLETED" and appt.encounter_id:
        encounter = db.get(Encounter, appt.encounter_id)
        now = datetime.now(timezone.utc)
        encounter.status, encounter.ended_at = "COMPLETED", now
        from app.services.billing_service import active_tariff, add_event_charge
        tariff = active_tariff(db, appt.branch_id, "OPD_CONSULTATION", now)
        if tariff and tariff.unit == "VISIT":
            add_event_charge(db, patient_id=appt.patient_id, branch_id=appt.branch_id, encounter_id=encounter.id,
                             charge_type="CONSULTATION", description="Completed outpatient consultation", amount=0,
                             source_entity_type="APPOINTMENT", source_entity_id=appt.id, tariff=tariff, occurred_at=now)
    appt.status = payload.status
    db.add(PatientEvent(patient_id=appt.patient_id, encounter_id=appt.encounter_id, actor_id=current_user.id,
                        event_type=f"APPOINTMENT_{appt.status}", title=f"Appointment {appt.status.replace('_', ' ').lower()}",
                        source_module="APPOINTMENTS"))
    log_audit(
        db,
        action="APPOINTMENT_STATUS_UPDATE",
        entity_type="APPOINTMENT",
        entity_id=appt.id,
        actor_id=current_user.id,
        actor_email=current_user.email,
        old_state={"status": previous}, new_state={"status": appt.status},
    )
    db.commit()
    return _ser_appt(appt)
