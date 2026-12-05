from datetime import datetime, timezone
import pytest
from PIL import Image
from app.models.patient import Patient

def test_clinical_ai_patient_summary(client, doctor_headers):
    # Fetch existing patient from test database seed
    res = client.get("/api/v1/patients", headers=doctor_headers)
    assert res.status_code == 200
    patients = res.json()
    assert len(patients) > 0
    patient_id = patients[0]["id"]

    summary_res = client.get(f"/api/v1/clinical-ai/patient-summary/{patient_id}", headers=doctor_headers)
    assert summary_res.status_code == 200
    data = summary_res.json()
    assert data["patient_id"] == patient_id
    assert "allergies" in data
    assert "active_conditions" in data
    assert "current_medications" in data
    assert "disclaimer" in data


def test_clinical_ai_vitals_history(client, doctor_headers):
    res = client.get("/api/v1/patients", headers=doctor_headers)
    patient_id = res.json()[0]["id"]

    vitals_res = client.get(f"/api/v1/clinical-ai/patient-vitals-history/{patient_id}?hours=48", headers=doctor_headers)
    assert vitals_res.status_code == 200
    data = vitals_res.json()
    assert "vitals" in data
    assert data["window_hours"] == 48


def test_clinical_ai_mar_flow(client, nurse_headers):
    res = client.get("/api/v1/patients", headers=nurse_headers)
    patient_id = res.json()[0]["id"]

    # Record administration
    post_res = client.post(
        f"/api/v1/clinical-ai/patient-mar/{patient_id}",
        json={
            "medicine_name": "Paracetamol 500mg",
            "dosage": "500mg",
            "route": "ORAL",
            "status": "ADMINISTERED",
            "notes": "Administered with water post-prandial"
        },
        headers=nurse_headers
    )
    assert post_res.status_code == 200
    record = post_res.json()
    assert record["medicine_name"] == "Paracetamol 500mg"
    assert record["status"] == "ADMINISTERED"

    # Fetch MAR
    get_res = client.get(f"/api/v1/clinical-ai/patient-mar/{patient_id}?days=7", headers=nurse_headers)
    assert get_res.status_code == 200
    mar_data = get_res.json()
    assert mar_data["administered_count"] >= 1
    assert any(r["medicine_name"] == "Paracetamol 500mg" for r in mar_data["records"])


def test_clinical_ai_doctor_workspace_predictions(client, doctor_headers):
    res = client.get("/api/v1/patients", headers=doctor_headers)
    patient_id = res.json()[0]["id"]

    ws_res = client.get(f"/api/v1/clinical-ai/doctor-workspace/{patient_id}", headers=doctor_headers)
    assert ws_res.status_code == 200
    data = ws_res.json()
    assert "predictions" in data
    assert "patient_risk" in data["predictions"]
    assert "length_of_stay" in data["predictions"]
    assert "readmission_risk" in data["predictions"]
    assert "safety" in data


def test_clinical_ai_imaging_upload(client, doctor_headers, tmp_path):
    res = client.get("/api/v1/patients", headers=doctor_headers)
    patient_id = res.json()[0]["id"]

    # Create a decodable image. The upload endpoint separately records an
    # inference failure for files that merely mimic a PNG signature.
    dummy_img = tmp_path / "test_chest_xray.png"
    Image.new("L", (28, 28), color=0).save(dummy_img)

    with open(dummy_img, "rb") as f:
        upload_res = client.post(
            f"/api/v1/clinical-ai/patient-imaging/{patient_id}/upload",
            data={
                "study_type": "XRAY",
                "body_region": "Chest PA",
                "clinical_indication": "Evaluating acute dyspnea"
            },
            files={"file": ("test_chest_xray.png", f, "image/png")},
            headers=doctor_headers
        )

    assert upload_res.status_code == 200
    study = upload_res.json()
    assert study["study_type"] == "XRAY"
    # A compatible Chest X-ray is analyzed with the persisted research artifact.
    # It is a decision-support result, never a signed radiology diagnosis.
    assert study["ai_analysis_status"] == "COMPLETED"
    assert study["status"] == "ANALYZED"
    assert study["ai_findings"]["model_version"]
    assert study["ai_findings"]["disclaimer"]
    assert len(study["ai_findings"]["probabilities"]) == 14
    assert study["content_sha256"] and len(study["content_sha256"]) == 64
    assert study["study_metadata"]["image_dimensions"] == {"width": 28, "height": 28}

    duplicate_img = open(dummy_img, "rb")
    duplicate = client.post(f"/api/v1/clinical-ai/patient-imaging/{patient_id}/upload", data={"study_type": "XRAY", "body_region": "Chest PA"}, files={"file": ("copy.png", duplicate_img, "image/png")}, headers=doctor_headers)
    duplicate_img.close()
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True

    # List studies
    list_res = client.get(f"/api/v1/clinical-ai/patient-imaging/{patient_id}", headers=doctor_headers)
    assert list_res.status_code == 200
    studies = list_res.json()
    assert any(s["id"] == study["id"] for s in studies)
