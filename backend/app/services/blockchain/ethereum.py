"""Local Hardhat adapter. Synthetic wallet custody is confined to one explicitly enrolled demo case."""
import hashlib
import json
from pathlib import Path

from fastapi import HTTPException
from web3 import Web3

ROOT = Path(__file__).resolve().parents[4] / "blockchain"
SCOPE = hashlib.sha256(b"CLINICAL_NOTE").digest()


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).digest()


def config(name):
    path = ROOT / name
    if not path.is_file():
        raise HTTPException(503, "Local contract or synthetic wallets have not been provisioned.")
    return json.loads(path.read_text())


def connect():
    meta = config("deployment.local.json")
    web = Web3(Web3.HTTPProvider("http://127.0.0.1:8545", request_kwargs={"timeout": 2}))
    if (web.eth.chain_id != 31337 or Web3.to_hex(web.eth.get_block(meta["block"]).hash) != meta["blockHash"]
            or Web3.to_hex(Web3.keccak(web.eth.get_code(meta["address"]))) != meta["codeHash"]):
        raise HTTPException(503, "Deployment identity mismatch. Check the local node.")
    return web, web.eth.contract(address=meta["address"], abi=config("artifacts/HealthcareConsent.json")["abi"])
