"""Persistent SHA-256 consent integrity chain; no clinical content is hashed."""
import hashlib
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.phase6 import ConsentLedgerEntry

GENESIS_HASH = "0" * 64
DEFAULT_DIRECTIVES = {"LABORATORY": True, "PHARMACY": True, "RADIOLOGY": True, "RESEARCH": False, "TELEMEDICINE": True}

def _digest(sequence_id, patient_id, department, purpose, action, timestamp, previous_hash):
    payload = f"{sequence_id}:{patient_id}:{department}:{purpose}:{action}:{timestamp}:{previous_hash}"
    return hashlib.sha256(payload.encode()).hexdigest()

def _timestamp_text(value):
    return value.replace(tzinfo=None).isoformat()

def _as_dict(row):
    return {"sequence_id": row.sequence_id, "patient_id": row.patient_id, "department": row.department, "purpose": row.purpose, "action": row.action, "is_granted": row.is_granted, "timestamp": _timestamp_text(row.timestamp), "previous_hash": row.previous_hash, "current_hash": row.current_hash}

def record_consent_transaction(db: Session, patient_id: str, department: str, purpose: str, is_granted: bool, created_by_id: str | None = None):
    last = db.query(ConsentLedgerEntry).order_by(ConsentLedgerEntry.sequence_id.desc()).with_for_update().first()
    sequence_id, previous_hash = ((last.sequence_id + 1, last.current_hash) if last else (1, GENESIS_HASH))
    timestamp, action = datetime.utcnow(), ("GRANT" if is_granted else "REVOKE")
    row = ConsentLedgerEntry(sequence_id=sequence_id, patient_id=patient_id, department=department, purpose=purpose, action=action, is_granted=is_granted, previous_hash=previous_hash, current_hash=_digest(sequence_id, patient_id, department, purpose, action, _timestamp_text(timestamp), previous_hash), created_by_id=created_by_id, timestamp=timestamp)
    db.add(row); db.flush()
    return _as_dict(row)

def get_patient_consent_status(db: Session, patient_id: str):
    directives = dict(DEFAULT_DIRECTIVES)
    rows = db.query(ConsentLedgerEntry).filter(ConsentLedgerEntry.patient_id == patient_id).order_by(ConsentLedgerEntry.sequence_id).all()
    for row in rows: directives[row.department] = row.is_granted
    return {"patient_id": patient_id, "directives": directives, "total_audit_events": len(rows)}

def verify_ledger_integrity(db: Session):
    rows, previous_hash = db.query(ConsentLedgerEntry).order_by(ConsentLedgerEntry.sequence_id).all(), GENESIS_HASH
    for index, row in enumerate(rows):
        expected = _digest(row.sequence_id, row.patient_id, row.department, row.purpose, row.action, _timestamp_text(row.timestamp), row.previous_hash)
        if row.sequence_id != index + 1 or row.previous_hash != previous_hash or row.current_hash != expected:
            return {"status": "COMPROMISED", "failure_index": index, "chain_intact": False}
        previous_hash = row.current_hash
    return {"status": "VALID", "total_records": len(rows), "chain_intact": True, "latest_block_hash": previous_hash}
