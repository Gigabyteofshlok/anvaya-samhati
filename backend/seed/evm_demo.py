"""Explicitly enroll one existing synthetic case on the development node."""
import json
from app.core.database import SessionLocal
from app.models.admission import Admission
from app.models.clinical import ClinicalNote
from app.models.patient import Patient
from app.services.blockchain.ethereum import ROOT, connect, digest
from eth_account import Account

def main():
    web, contract = connect()
    path = ROOT / "wallets.local.json"
    with SessionLocal() as db:
        patient = db.query(Patient).filter_by(patient_id="DEMO-DB70-068").one()
        assert patient.last_name.endswith("[SYNTHETIC DEMO]")
        stay = db.query(Admission).filter_by(patient_id=patient.id, status="ACTIVE").one()
        note = db.query(ClinicalNote).filter_by(patient_id=patient.id, admission_id=stay.id).filter(
            ClinicalNote.title.like("%clinician review pending"), ClinicalNote.content.like("[SYNTHETIC DEMO]%")).one()
        ids = {"patient":patient.id, "provider":stay.attending_doctor_id, "note":note.id}
    if not path.exists():
        with path.open("x") as out:
            json.dump({**ids, **{role+"_key":Account.create().key.hex() for role in ("patient","provider")}},out)
    cfg = json.loads(path.read_text())
    assert all(cfg[k]==v for k,v in ids.items())
    for role in ("patient","provider"):
        wallet = Account.from_key(cfg[role+"_key"]).address
        identifier = digest(cfg[role])
        address = getattr(contract.functions,role+"Wallet")(identifier).call()
        if int(address,16)==0:
            receipt=web.eth.wait_for_transaction_receipt(getattr(contract.functions,"register"+role.title())(identifier,wallet).transact({"from":web.eth.accounts[0]}))
            assert receipt.status==1
        elif address!=wallet:
            raise RuntimeError("Conflicting registration")
        if web.eth.get_balance(wallet)<10**16:
            web.eth.wait_for_transaction_receipt(web.eth.send_transaction({"from":web.eth.accounts[0],"to":wallet,"value":10**17}))
    print("Synthetic case enrolled")
if __name__=="__main__":
    main()
