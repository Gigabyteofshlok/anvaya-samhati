"""Persistent PHI-Free SHA-256 Blockchain Integrity Chain."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.platform_ops import BlockchainBlock

GENESIS_HASH = "0" * 64


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_meta(meta: Optional[Dict[str, Any]]) -> str:
    return json.dumps(meta or {}, sort_keys=True, separators=(",", ":"), default=str)


def _compute_block_hash(
    block_index: int,
    previous_hash: str,
    payload_hash: str,
    timestamp_iso: str,
    event_type: str,
    entity_type: str,
    entity_id: str,
    document_version: int,
    safe_metadata: Optional[Dict[str, Any]],
) -> str:
    body = (
        f"{block_index}|{previous_hash}|{payload_hash}|{timestamp_iso}|"
        f"{event_type}|{entity_type}|{entity_id}|{document_version}|{_canonical_meta(safe_metadata)}"
    )
    return sha256_text(body)


def _ts_iso(dt: datetime) -> str:
    return dt.replace(tzinfo=None).isoformat()


def _serialize_block(b: BlockchainBlock) -> Dict[str, Any]:
    return {
        "id": b.id,
        "block_index": b.block_index,
        "previous_hash": b.previous_hash,
        "payload_hash": b.payload_hash,
        "block_hash": b.block_hash,
        "nonce": b.nonce,
        "event_type": b.event_type,
        "entity_type": b.entity_type,
        "entity_id": b.entity_id,
        "document_version": b.document_version,
        "safe_metadata": b.safe_metadata_json or {},
        "timestamp": _ts_iso(b.timestamp),
    }


def record_integrity_block(
    db: Session,
    *,
    event_type: str,
    entity_type: str,
    entity_id: str,
    content_bytes: bytes,
    stored_digest: Optional[str] = None,
    document_version: Optional[int] = None,
    safe_metadata: Optional[Dict[str, Any]] = None,
    actor_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Appends a verifiable PHI-free integrity block to PostgreSQL blockchain_blocks."""
    last = db.query(BlockchainBlock).order_by(BlockchainBlock.block_index.desc()).with_for_update().first()
    block_index = (last.block_index + 1) if last else 1
    previous_hash = last.block_hash if last else GENESIS_HASH

    if document_version is None:
        prev_count = (
            db.query(BlockchainBlock)
            .filter(BlockchainBlock.entity_type == entity_type, BlockchainBlock.entity_id == entity_id)
            .count()
        )
        document_version = prev_count + 1

    payload_hash = stored_digest or sha256_bytes(content_bytes)
    ts = datetime.now(timezone.utc).replace(tzinfo=None)
    block_hash = _compute_block_hash(
        block_index=block_index,
        previous_hash=previous_hash,
        payload_hash=payload_hash,
        timestamp_iso=_ts_iso(ts),
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        document_version=document_version,
        safe_metadata=safe_metadata,
    )

    row = BlockchainBlock(
        block_index=block_index,
        previous_hash=previous_hash,
        payload_hash=payload_hash,
        block_hash=block_hash,
        nonce=0,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        document_version=document_version,
        safe_metadata_json=safe_metadata or {},
        actor_id=actor_id,
        timestamp=ts,
    )
    db.add(row)
    db.flush()
    return _serialize_block(row)


def verify_blockchain_integrity(db: Session) -> Dict[str, Any]:
    """Cryptographically verifies every block link and hash in blockchain_blocks."""
    blocks = db.query(BlockchainBlock).order_by(BlockchainBlock.block_index.asc()).all()
    prev = GENESIS_HASH
    for idx, b in enumerate(blocks):
        expected_index = idx + 1
        expected_hash = _compute_block_hash(
            block_index=b.block_index,
            previous_hash=b.previous_hash,
            payload_hash=b.payload_hash,
            timestamp_iso=_ts_iso(b.timestamp),
            event_type=b.event_type,
            entity_type=b.entity_type,
            entity_id=b.entity_id,
            document_version=b.document_version,
            safe_metadata=b.safe_metadata_json,
        )
        if b.block_index != expected_index or b.previous_hash != prev or b.block_hash != expected_hash:
            return {
                "status": "COMPROMISED",
                "chain_intact": False,
                "total_blocks": len(blocks),
                "failure_block_index": b.block_index,
                "expected_hash": expected_hash,
                "stored_hash": b.block_hash,
            }
        prev = b.block_hash
    return {
        "status": "VALID",
        "chain_intact": True,
        "total_blocks": len(blocks),
        "latest_block_hash": prev,
    }


def verify_document_integrity(
    db: Session,
    entity_type: str,
    entity_id: str,
    candidate_bytes: bytes,
) -> Dict[str, Any]:
    """Compares candidate document SHA-256 against the latest anchored on-chain payload_hash."""
    latest = (
        db.query(BlockchainBlock)
        .filter(BlockchainBlock.entity_type == entity_type, BlockchainBlock.entity_id == entity_id)
        .order_by(BlockchainBlock.block_index.desc())
        .first()
    )
    candidate_hash = sha256_bytes(candidate_bytes)
    if not latest:
        return {
            "verified": False,
            "status": "NOT_ANCHORED",
            "candidate_hash": candidate_hash,
            "anchored_hash": None,
        }
    matched = candidate_hash == latest.payload_hash
    return {
        "verified": matched,
        "status": "VERIFIED_MATCH" if matched else "TAMPER_DETECTED",
        "entity_type": entity_type,
        "entity_id": entity_id,
        "document_version": latest.document_version,
        "block_index": latest.block_index,
        "block_hash": latest.block_hash,
        "candidate_hash": candidate_hash,
        "anchored_hash": latest.payload_hash,
    }


def demonstrate_tamper_detection(db: Session, target_block_index: Optional[int] = None) -> Dict[str, Any]:
    """Runs non-destructive in-memory tamper test on a cloned copy of the chain."""
    blocks = db.query(BlockchainBlock).order_by(BlockchainBlock.block_index.asc()).all()
    if not blocks:
        return {
            "status": "NO_BLOCKS_TO_TEST",
            "tamper_detected": False,
            "message": "Record at least one integrity block first.",
        }

    cloned: List[Dict[str, Any]] = [_serialize_block(b) for b in blocks]
    idx_to_tamper = (target_block_index - 1) if target_block_index and 1 <= target_block_index <= len(cloned) else 0
    original_payload_hash = cloned[idx_to_tamper]["payload_hash"]
    flipped_char = "0" if original_payload_hash[0] != "0" else "1"
    cloned[idx_to_tamper]["payload_hash"] = flipped_char + original_payload_hash[1:]

    prev = GENESIS_HASH
    for pos, blk in enumerate(cloned):
        recomputed = _compute_block_hash(
            block_index=blk["block_index"],
            previous_hash=blk["previous_hash"],
            payload_hash=blk["payload_hash"],
            timestamp_iso=blk["timestamp"],
            event_type=blk["event_type"],
            entity_type=blk["entity_type"],
            entity_id=blk["entity_id"],
            document_version=blk["document_version"],
            safe_metadata=blk["safe_metadata"],
        )
        if blk["previous_hash"] != prev or blk["block_hash"] != recomputed:
            return {
                "status": "TAMPER_CAUGHT",
                "tamper_detected": True,
                "tampered_block_index": blk["block_index"],
                "original_payload_hash": original_payload_hash,
                "modified_payload_hash": blk["payload_hash"],
                "stored_block_hash": blk["block_hash"],
                "recomputed_block_hash": recomputed,
                "database_mutated": False,
            }
        prev = blk["block_hash"]
    return {"status": "UNEXPECTED_PASS", "tamper_detected": False, "database_mutated": False}
