def test_fhir_patient_and_observations_are_database_backed(client, doctor_headers):
    patient = client.get("/api/v1/patients?q=ANV-000001", headers=doctor_headers).json()[0]

    patient_response = client.get(f"/api/v1/fhir/Patient/{patient['id']}", headers=doctor_headers)
    assert patient_response.status_code == 200
    resource = patient_response.json()
    assert resource["resourceType"] == "Patient"
    assert resource["id"] == patient["id"]
    assert resource["identifier"][0]["value"] == patient["patient_id"]

    missing_patient = client.get("/api/v1/fhir/Patient/not-a-patient", headers=doctor_headers)
    assert missing_patient.status_code == 404

    observations = client.get(f"/api/v1/fhir/Observation?patient={patient['id']}", headers=doctor_headers)
    assert observations.status_code == 200
    bundle = observations.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["total"] == len(bundle["entry"])
    assert all(entry["resource"]["subject"]["reference"] == f"Patient/{patient['id']}" for entry in bundle["entry"])
