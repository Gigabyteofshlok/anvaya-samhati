"""Exercise the running FastAPI, PostgreSQL and local contract using the seeded demo administrator."""
import os
import time
from uuid import uuid4
import requests

def main():
    from seed.seeder import DEMO_PASSWORD
    base="http://localhost:5173/api/v1"
    session=requests.Session()
    def call(method,path,**kwargs):
        response=session.request(method,base+path,timeout=20,**kwargs)
        response.raise_for_status()
        return response.json()
    session.headers["Authorization"]="Bearer "+call("POST","/auth/login",json={"username_or_email":"superadmin","password":DEMO_PASSWORD})["access_token"]
    assert call("GET","/evm/status")["online"]
    def send(op):
        body={"operation":op,"key":str(uuid4()),"expiry":int(time.time())+3600 if op=="grant" else 0}
        tx=call("POST","/evm/transactions",json=body)
        assert tx["status"]=="CONFIRMED",tx
        assert call("POST","/evm/transactions",json=body)["tx_hash"]==tx["tx_hash"]
        detail=call("GET","/evm/transactions/"+tx["id"])
        assert detail["events"] and detail["block_number"]==tx["block_number"]
        print(op,tx["tx_hash"],tx["block_number"],detail["events"][0]["name"])
    send("grant")
    assert call("GET","/evm/status")["consent"]
    if not call("GET","/evm/verify")["verified"]:
        send("anchor")
    assert call("GET","/evm/verify")["verified"]
    assert not call("GET","/evm/verify?modified_copy=true")["verified"]
    send("revoke")
    assert not call("GET","/evm/status")["consent"]
    print("Original verified; modified copy failed; future provider anchoring permission revoked.")
if __name__=="__main__":
    main()

