import json
import shutil
import socket
import subprocess
import time
from uuid import uuid4

import pytest
from eth_account import Account
from requests.exceptions import ConnectionError
from web3 import Web3

from app.api.deps import get_db
from app.api.v1 import evm
from app.main import app
from app.models.clinical import ClinicalNote
from app.models.evm import EvmOperation
from app.services.blockchain.ethereum import ROOT, digest


def test_offline_anchor_retry_and_real_receipt(client, admin_headers, doctor_headers, monkeypatch):
    cli = ROOT / "node_modules/hardhat/internal/cli/cli.js"
    if not cli.exists():
        pytest.skip("Install blockchain npm dependencies to run the local EVM integration")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([shutil.which("node"), str(cli), "node", "--hostname", "127.0.0.1", "--port", str(port)],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        web = Web3(Web3.HTTPProvider(f"http://127.0.0.1:{port}"))
        for _ in range(80):
            if web.is_connected():
                break
            time.sleep(.1)
        artifact = json.loads((ROOT / "artifacts/HealthcareConsent.json").read_text())
        factory = web.eth.contract(abi=artifact["abi"],bytecode=artifact["bytecode"])
        receipt = web.eth.wait_for_transaction_receipt(factory.constructor().transact({"from":web.eth.accounts[0]}))
        contract = web.eth.contract(address=receipt.contractAddress,abi=artifact["abi"])
        db = next(app.dependency_overrides[get_db]())
        note = db.query(ClinicalNote).first()
        assert note
        patient, provider = Account.create(), Account.create()
        cfg={"patient":note.patient_id,"provider":"synthetic-provider","patient_key":patient.key,"provider_key":provider.key}
        for role, acct in (("Patient",patient),("Provider",provider)):
            call=getattr(contract.functions,"register"+role)(digest(cfg[role.lower()]),acct.address)
            web.eth.wait_for_transaction_receipt(call.transact({"from":web.eth.accounts[0]}))
            web.eth.wait_for_transaction_receipt(web.eth.send_transaction({"from":web.eth.accounts[0],"to":acct.address,"value":10**17}))
        monkeypatch.setattr(evm,"case",lambda db,user:(cfg,note))
        monkeypatch.setattr(evm,"config",lambda _:{"blockHash":Web3.to_hex(receipt.blockHash),"address":contract.address})
        monkeypatch.setattr(evm,"connect",lambda:(web,contract))
        def submit(body):
            r=client.post("/api/v1/evm/transactions",headers=admin_headers,json=body)
            assert r.status_code==200,r.text
            return r.json()
        grant={"operation":"grant","key":str(uuid4()),"expiry":int(time.time())+600}
        assert client.post("/api/v1/evm/transactions",headers=doctor_headers,json=grant).status_code==403
        assert submit(grant)["status"]=="CONFIRMED"
        def offline():
            raise ConnectionError("offline")
        monkeypatch.setattr(evm,"connect",offline)
        anchor={"operation":"anchor","key":str(uuid4())}
        assert submit(anchor)["status"]=="PENDING"
        monkeypatch.setattr(evm,"connect",lambda:(web,contract))
        confirmed=submit(anchor)
        assert confirmed["status"]=="CONFIRMED" and confirmed["block_number"]>0
        assert submit(anchor)["tx_hash"]==db.get(EvmOperation,anchor["key"]).tx_hash
        assert contract.functions.anchorCount().call()==1
        assert client.get("/api/v1/evm/verify",headers=admin_headers).json()["verified"]
        assert not client.get("/api/v1/evm/verify?modified_copy=true",headers=admin_headers).json()["verified"]
    finally:
        proc.terminate()
        proc.wait(timeout=10)
