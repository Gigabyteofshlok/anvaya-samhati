"""Local smart-contract explorer for the explicitly enrolled synthetic patient."""
from time import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from requests.exceptions import RequestException
from sqlalchemy import text
from sqlalchemy.orm import Session
from web3 import Web3
from web3.exceptions import TransactionNotFound, TimeExhausted, Web3RPCError

from app.api.deps import require_permission
from app.core.database import get_db
from app.models.clinical import ClinicalNote
from app.models.evm import EvmOperation
from app.models.patient import Patient
from app.services.blockchain.chain import record_integrity_block
from app.services.blockchain.ethereum import SCOPE, config, connect, digest
from app.services.consent.ledger import record_consent_transaction

router = APIRouter(prefix="/evm", tags=["Local smart contract"])
read = Depends(require_permission("blockchain.view"))
write = Depends(require_permission("consent.manage"))
database = Depends(get_db)


def case(db, user):
    cfg = config("wallets.local.json")
    patient = db.get(Patient, cfg["patient"])
    note = db.get(ClinicalNote, cfg["note"])
    if not patient or patient.patient_id != "DEMO-DB70-068" or not patient.last_name.endswith("[SYNTHETIC DEMO]"):
        raise HTTPException(409, "Synthetic enrollment does not match this database.")
    if user.role != "SUPER_ADMIN" and (not user.branch_id or user.branch_id != patient.registered_branch_id):
        raise HTTPException(403, "Outside the enrolled branch.")
    if not note or note.patient_id != patient.id or not note.content.startswith("[SYNTHETIC DEMO]"):
        raise HTTPException(409, "Synthetic report unavailable.")
    return cfg, note


def summary(row):
    return {key:getattr(row,key) for key in ("id","operation","status","tx_hash","block_number","address","created_at")}


@router.get("/status")
def status(db: Session = database, user=read):
    meta = config("deployment.local.json")
    cfg, note = case(db,user)
    rows = db.query(EvmOperation).filter_by(deployment=meta["blockHash"],patient_id=note.patient_id).order_by(EvmOperation.created_at.desc()).limit(50)
    result = {**meta,"online":False,"transactions":[{**summary(row),"expiry":row.payload["expiry"]} for row in rows],
              "patient": "DEMO-DB70-068", "note":note.id, "provider":cfg["provider"]}
    try:
        web,c = connect()
        result.update(online=True,latestBlock=web.eth.block_number,anchorCount=c.functions.anchorCount().call(),
                      consent=c.functions.hasValidConsent(digest(cfg["patient"]),digest(cfg["provider"]),SCOPE).call())
    except (RequestException, Web3RPCError, HTTPException):
        pass
    return result


class Command(BaseModel):
    key: UUID
    operation: Literal["grant","revoke","anchor"]
    expiry: int = Field(default=0, ge=0, lt=2**63)


@router.post("/transactions")
def submit(body: Command, db: Session = database, user=write):
    if user.role != "SUPER_ADMIN":
        raise HTTPException(403, "Synthetic wallet demonstration requires a demo administrator.")
    cfg,note = case(db,user)
    meta=config("deployment.local.json")
    key=str(body.key)
    def lock():
        db.execute(text("SELECT pg_advisory_xact_lock(75332811)"))
    lock()
    row=db.get(EvmOperation,key)
    contents=note.content.encode("utf-8")
    payload={"provider":cfg["provider"],"note":note.id,"expiry":body.expiry,"digest":digest(note.content).hex() if body.operation=="anchor" else None}
    if row:
        payload["digest"] = row.payload["digest"]
        if (row.operation,row.deployment,row.actor_id,row.payload)!=(body.operation,meta["blockHash"],user.id,payload):
            raise HTTPException(409,"Idempotency key conflicts with another request or document version.")
        if row.status!="PENDING":
            return summary(row)
    else:
        if body.operation=="grant" and not time()<body.expiry<=time()+86400*30:
            raise HTTPException(422,"Choose a future expiry within 30 days.")
        row=EvmOperation(id=key,actor_id=user.id,patient_id=note.patient_id,address=meta["address"],
                         deployment=meta["blockHash"],payload=payload,operation=body.operation)
        db.add(row)
        db.commit()
    try:
        lock()
        db.refresh(row)
        if row.status!="PENDING":
            return summary(row)
        first=db.query(EvmOperation).filter_by(deployment=row.deployment,status="PENDING").order_by(EvmOperation.created_at,EvmOperation.id).first()
        if first.id!=row.id:
            return summary(row)
        web,c=connect()
        patient,provider=digest(cfg["patient"]),digest(cfg["provider"])
        if not row.signed_tx:
            if body.operation=="anchor":
                method=c.functions.anchorMedicalRecord(patient,bytes.fromhex(payload["digest"]),SCOPE)
            elif body.operation=="grant":
                method=c.functions.grantConsent(patient,provider,SCOPE,body.expiry)
            else:
                method=c.functions.revokeConsent(patient,provider)
            account=web.eth.account.from_key(cfg["provider_key" if body.operation=="anchor" else "patient_key"])
            tx=method.build_transaction({"from":account.address,"nonce":web.eth.get_transaction_count(account.address,"pending"),
                                         "gas":260000,"gasPrice":web.eth.gas_price,"chainId":31337})
            signed=account.sign_transaction(tx)
            row.signed_tx=Web3.to_hex(signed.raw_transaction)
            row.tx_hash=Web3.to_hex(signed.hash)
            db.commit()
            lock()
            db.refresh(row)
            if row.status!="PENDING":
                return summary(row)
        try:
            receipt=web.eth.get_transaction_receipt(row.tx_hash)
        except TransactionNotFound:
            try:
                web.eth.send_raw_transaction(row.signed_tx)
            except Web3RPCError:
                # A local node can report a revert after mining the signed transaction.
                pass
            receipt=web.eth.wait_for_transaction_receipt(row.tx_hash,timeout=4,poll_latency=.1)
        row.block_number=receipt.blockNumber
        row.status="CONFIRMED" if receipt.status==1 else "REVERTED"
        if receipt.status==1:
            if row.operation=="anchor":
                record_integrity_block(db,event_type="EVM_RECORD_ANCHORED",entity_type="CLINICAL_NOTE",
                                       entity_id=note.id,content_bytes=contents,stored_digest=row.payload["digest"],actor_id=user.id,safe_metadata={"transaction":row.tx_hash})
            else:
                record_consent_transaction(db,note.patient_id,"EVM_DEMO","NOTE:"+cfg["provider"],row.operation=="grant",user.id)
        db.commit()
    except (RequestException,TimeExhausted,TransactionNotFound,Web3RPCError):
        db.rollback()
    return summary(row)


@router.get("/transactions/{key}")
def details(key:UUID, db:Session=database,user=read):
    _,note=case(db,user)
    row=db.get(EvmOperation,str(key))
    if not row or row.patient_id!=note.patient_id:
        raise HTTPException(404,"Unknown operation.")
    result={**summary(row),"expiry":row.payload["expiry"],"events":[]}
    if row.tx_hash and row.deployment==config("deployment.local.json")["blockHash"]:
        web,c=connect()
        try:
            receipt=web.eth.get_transaction_receipt(row.tx_hash)
            event={"grant":"ConsentGranted","revoke":"ConsentRevoked","anchor":"RecordAnchored"}[row.operation]
            for log in getattr(c.events,event)().process_receipt(receipt):
                result["events"].append({"name":event,"index":log.logIndex})
        except TransactionNotFound:
            pass
    return result


@router.get("/verify")
def verify(modified_copy:bool=False,db:Session=database,user=read):
    cfg,note=case(db,user)
    _,c=connect()
    raw=digest(note.content+(" [modified verification copy]" if modified_copy else ""))
    patient,provider,scope,_=c.functions.getRecordAnchor(raw).call()
    return {"sha256":raw.hex(),"verified":patient==digest(cfg["patient"]) and provider==digest(cfg["provider"]) and scope==SCOPE,
            "modified_copy":modified_copy}

