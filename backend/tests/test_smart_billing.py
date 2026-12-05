def test_tariff_requires_approval_and_final_invoice_is_frozen(client, admin_headers, reception_headers):
    from datetime import date

    patient = client.get("/api/v1/patients?limit=1", headers=admin_headers).json()[0]
    draft = {"branch_id": patient["registered_branch_id"], "service_code": "LAB_RCM_TEST",
             "department": "Laboratory", "unit": "ITEM", "price": "125.50",
             "tax_percent": "10", "effective_on": date(2020, 1, 1).isoformat()}
    assert client.post("/api/v1/billing/tariffs", headers=reception_headers, json=draft).status_code == 403
    ambiguous = client.post("/api/v1/billing/tariffs", headers=admin_headers, json={
        **draft, "service_code": "ANAESTHETIST", "unit": "UNCONFIRMED",
    }).json()
    assert client.post(f"/api/v1/billing/tariffs/{ambiguous['id']}/approve", headers=admin_headers).status_code == 409
    rate = client.post("/api/v1/billing/tariffs", headers=admin_headers, json=draft)
    assert rate.status_code == 201
    tariff_id = rate.json()["id"]
    assert client.post(f"/api/v1/billing/tariffs/{tariff_id}/approve", headers=admin_headers).status_code == 200
    catalog = client.post("/api/v1/laboratory/catalog", headers=admin_headers, json={
        "code": "RCM_TEST", "name": "RCM QA service", "category": "TEST", "price": 333,
    }).json()
    order = client.post("/api/v1/laboratory/orders", headers=admin_headers, json={
        "patient_id": patient["id"], "branch_id": patient["registered_branch_id"], "test_id": catalog["id"],
    }).json()["id"]
    prefix = f"/api/v1/laboratory/orders/{order}"
    assert client.post(f"{prefix}/collect", headers=admin_headers).status_code == 200
    assert client.post(f"{prefix}/result", headers=admin_headers, json={"result_value": "13.2", "flag": "NORMAL"}).status_code == 201
    assert client.post(f"{prefix}/verify", headers=admin_headers).status_code == 200
    invoices = client.get("/api/v1/billing/invoices", headers=admin_headers, params={"patient_id": patient["id"]}).json()
    invoice = next(row for row in invoices if any(item["source_entity_id"] == order for item in row["items"]))
    charge, = [item for item in invoice["items"] if item["source_entity_id"] == order]
    assert charge["amount"] == 125.50
    assert charge["tariff_snapshot"]["tariff_id"] == tariff_id
    assert charge["tariff_snapshot"]["tax_amount"] == "12.55"
    path = f"/api/v1/billing/invoices/{invoice['id']}"
    final = client.post(f"{path}/finalize", headers=admin_headers)
    assert final.status_code == 200 and final.json()["finalized_at"]
    assert client.patch(f"{path}/discount", headers=admin_headers,
                        json={"mode": "FIXED", "value": 1, "reason": "Test adjustment"}).status_code == 409


def test_discount_payment_verification_and_billing_documents(client, admin_headers, reception_headers):
    patient = client.get("/api/v1/patients?limit=1", headers=admin_headers).json()[0]
    catalog = client.post("/api/v1/laboratory/catalog", headers=admin_headers, json={
        "code": "BILLING-QA", "name": "Billing QA service", "category": "TEST", "price": 400,
    }).json()
    created = client.post("/api/v1/laboratory/orders", headers=admin_headers, json={
        "patient_id": patient["id"], "branch_id": patient["registered_branch_id"], "test_id": catalog["id"],
    })
    assert created.status_code == 201
    order = created.json()["id"]
    before = client.get("/api/v1/billing/invoices", headers=admin_headers, params={"patient_id": patient["id"]}).json()
    assert all(item["source_entity_id"] != order for row in before for item in row["items"])
    assert client.post(f"/api/v1/laboratory/orders/{order}/collect", headers=admin_headers).status_code == 200
    assert client.post(f"/api/v1/laboratory/orders/{order}/result", headers=admin_headers, json={"result_value": "13.2", "flag": "NORMAL"}).status_code == 201
    invoices = client.get("/api/v1/billing/invoices", headers=admin_headers, params={"patient_id": patient["id"]}).json()
    invoice = next(i for i in invoices if any(row["source_entity_id"] == created.json()["id"] for row in i["items"]))
    path = f"/api/v1/billing/invoices/{invoice['id']}"
    discount = {"mode": "PERCENT", "value": 25, "reason": "Approved demo discount"}
    assert client.patch(f"{path}/discount", headers=reception_headers, json=discount).status_code == 403
    updated = client.patch(f"{path}/discount", headers=admin_headers, json=discount).json()
    assert updated["outstanding_balance"] == round(updated["subtotal"] * .75 + updated["tax_amount"], 2)
    data = {"amount": 100, "payment_method": "UPI", "reference_number": "BANK-QA-001"}
    assert client.post(f"{path}/payments", headers=admin_headers, json=data).status_code == 422
    data["verified_externally"] = True
    payment = client.post(f"{path}/payments", headers=admin_headers, json=data)
    assert payment.status_code == 201
    assert client.post(f"{path}/payments", headers=admin_headers, json=data).status_code == 409
    assert client.get(f"{path}/document", headers=reception_headers).status_code == 403
    for params in ({}, {"payment_id": payment.json()["id"]}):
        pdf = client.get(f"{path}/document", headers=admin_headers, params=params)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert "no-store" in pdf.headers["cache-control"]
