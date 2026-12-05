"""ANVAYA SAṂHATI — Branch Retrieval & Patient Registration Integration Test
Verifies that:
1. /api/v1/organization/branches returns all active hospital branches with id, name, and code.
2. An authenticated user can retrieve branches.
3. Patient registration succeeds with the selected registered_branch_id.
4. Patient details retain and return the registered branch association.
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

def test_organization_branches_endpoint(client, reception_headers):
    # Verify branches endpoint returns active branches
    response = client.get("/api/v1/organization/branches", headers=reception_headers)
    assert response.status_code == 200, f"Failed to get branches: {response.text}"
    branches = response.json()
    assert isinstance(branches, list)
    assert len(branches) >= 1, "At least one active branch should be present"

    branch = branches[0]
    assert "id" in branch
    assert "name" in branch
    assert "code" in branch
    assert "is_active" in branch
    assert branch["is_active"] is True

def test_patient_registration_with_branch(client, reception_headers):
    # 1. Fetch branches dynamically
    branches_res = client.get("/api/v1/organization/branches", headers=reception_headers)
    assert branches_res.status_code == 200
    branches = branches_res.json()
    assert len(branches) > 0
    target_branch = branches[0]

    # 2. Register a new patient selecting that branch
    patient_payload = {
        "first_name": "Siddharth",
        "last_name": "Kulkarni",
        "date_of_birth": "1988-06-15",
        "gender": "MALE",
        "mobile": "+919876543210",
        "email": "siddharth.k@example.com",
        "address": "42 Shivaji Park, Dadar",
        "registered_branch_id": target_branch["id"],
        "emergency_contact": {
            "name": "Ananya Kulkarni",
            "phone": "+919876543211",
            "relationship_type": "SPOUSE",
            "is_primary": True
        }
    }

    create_res = client.post("/api/v1/patients", json=patient_payload, headers=reception_headers)
    assert create_res.status_code in (200, 201), f"Failed to create patient: {create_res.text}"
    created_patient = create_res.json()

    assert created_patient["first_name"] == "Siddharth"
    assert created_patient["last_name"] == "Kulkarni"
    assert created_patient["registered_branch_id"] == target_branch["id"]
    patient_id = created_patient["id"]

    # 3. Retrieve patient 360 record
    get_res = client.get(f"/api/v1/patients/{patient_id}", headers=reception_headers)
    assert get_res.status_code == 200, f"Failed to fetch patient: {get_res.text}"
    patient_detail = get_res.json()
    assert patient_detail["registered_branch_id"] == target_branch["id"]
    assert patient_detail["registered_branch_name"] == target_branch["name"]
