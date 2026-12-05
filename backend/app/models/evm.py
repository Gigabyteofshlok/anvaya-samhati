from datetime import datetime
from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text
from app.core.database import Base


class EvmOperation(Base):
    __tablename__ = "evm_operations"
    id = Column(String(36), primary_key=True)
    deployment = Column(String(66), nullable=False)
    patient_id = Column(String(36), ForeignKey("patients.id"), nullable=False)
    actor_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    operation = Column(String(10), nullable=False)
    payload = Column(JSON, nullable=False)
    status = Column(String(16), nullable=False, default="PENDING")
    signed_tx = Column(Text)
    tx_hash = Column(String(66))
    block_number = Column(Integer)
    address = Column(String(42), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
