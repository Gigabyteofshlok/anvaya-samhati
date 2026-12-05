from datetime import datetime, timedelta, timezone


def test_fluid_observation_is_scoped_and_persisted(client, doctor_headers, reception_headers):
    patients = client.get("/api/v1/patients?status_filter=ADMITTED", headers=doctor_headers).json()
    patient = client.get(f"/api/v1/patients/{patients[0]['id']}", headers=doctor_headers).json()
    path = f"/api/v1/clinical-ai/patient-fluids/{patient['id']}"
    assert client.get(path, headers=reception_headers).status_code == 403
    assert client.get(path, headers=doctor_headers).json() == []
    payload = {
        "admission_id": patient["active_admission"]["id"], "category": "oral",
        "volume_ml": 180, "observed_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
    }
    assert client.post(path, headers=doctor_headers, json={**payload, "volume_ml": -1}).status_code == 422
    assert client.post(path, headers=doctor_headers, json={**payload, "admission_id": "wrong"}).status_code == 404
    created = client.post(path, headers=doctor_headers, json=payload)
    assert created.status_code == 201
    records = client.get(path, headers=doctor_headers).json()
    assert [(row["id"], row["direction"], row["volume_ml"]) for row in records] == [
        (created.json()["id"], "INTAKE", 180)
    ]
