"""Blockchain Integrity API — PHI-free SHA-256 hash chain, verification, and tamper detection."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.identity import User
from app.models.platform_ops import BlockchainBlock
from app.services.blockchain.chain import (
    _serialize_block,
    demonstrate_tamper_detection,
    record_integrity_block,
    verify_blockchain_integrity,
    verify_document_integrity,
)

router = APIRouter(prefix="/blockchain", tags=["Blockchain Integrity"])


class AnchorRecordIn(BaseModel):
    event_type: str = Field(..., min_length=3, max_length=80)
    entity_type: str = Field(..., min_length=2, max_length=60)
    entity_id: str = Field(..., min_length=1, max_length=80)
    content_text: str = Field(..., min_length=1, description="Off-chain content to SHA-256 hash; never stored on-chain")
    document_version: Optional[int] = None
    safe_metadata: Optional[Dict[str, Any]] = None


class VerifyDocumentIn(BaseModel):
    entity_type: str
    entity_id: str
    content_text: str


@router.get("/blocks")
def list_blocks(
    limit: int = Query(default=50, ge=1, le=200),
    entity_type: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("blockchain.view")),
) -> List[Dict[str, Any]]:
    q = db.query(BlockchainBlock)
    if entity_type:
        q = q.filter(BlockchainBlock.entity_type == entity_type)
    rows = q.order_by(desc(BlockchainBlock.block_index)).limit(limit).all()
    return [_serialize_block(r) for r in rows]


@router.post("/anchor")
def anchor_document_hash(
    payload: AnchorRecordIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("blockchain.view")),
) -> Dict[str, Any]:
    block = record_integrity_block(
        db,
        event_type=payload.event_type,
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        content_bytes=payload.content_text.encode("utf-8"),
        document_version=payload.document_version,
        safe_metadata=payload.safe_metadata,
        actor_id=current_user.id,
    )
    db.commit()
    return block


@router.get("/verify")
def verify_chain(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("blockchain.view")),
) -> Dict[str, Any]:
    return verify_blockchain_integrity(db)


@router.post("/verify-document")
def verify_document(
    payload: VerifyDocumentIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("blockchain.view")),
) -> Dict[str, Any]:
    return verify_document_integrity(db, payload.entity_type, payload.entity_id, payload.content_text.encode("utf-8"))


@router.post("/tamper-demo")
def run_tamper_demo(
    block_index: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("blockchain.view")),
) -> Dict[str, Any]:
    """Demonstrates cryptographic tamper detection on an in-memory copy without altering PostgreSQL."""
    return demonstrate_tamper_detection(db, block_index)
