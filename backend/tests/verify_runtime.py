import requests

def verify():
    # 1. Login as doctor
    res = requests.post(
        "http://127.0.0.1:8010/api/v1/auth/login",
        json={"username_or_email": "drsharma@anvaya.demo", "password": "DemoPassword123!"}
    )
    assert res.status_code == 200, f"Login failed: {res.text}"
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[1] Logged in as Dr. Rajesh Sharma. JWT token acquired.")

    # 2. Get patients
    pts = requests.get("http://127.0.0.1:8010/api/v1/patients", headers=headers).json()
    assert len(pts) > 0, "No patients found"
    patient = pts[0]
    pid = patient["id"]
    print(f"[2] Active patient selected: {patient['first_name']} {patient['last_name']} ({patient['patient_id']})")

    # 3. Patient Clinical AI Summary
    summary = requests.get(f"http://127.0.0.1:8010/api/v1/clinical-ai/patient-summary/{pid}", headers=headers).json()
    print(f"[3] Clinical Summary: Age {summary['age']}, Gender {summary['gender']}, Allergies: {summary['allergies']}, Conditions: {summary['active_conditions']}")

    # 4. Live ML Predictions
    preds = requests.get(f"http://127.0.0.1:8010/api/v1/clinical-ai/doctor-workspace/{pid}", headers=headers).json()
    print(f"[4] ML Predictions: {preds['predictions']}")

    # 5. Vitals history
    vitals = requests.get(f"http://127.0.0.1:8010/api/v1/clinical-ai/patient-vitals-history/{pid}?hours=48", headers=headers).json()
    print(f"[5] Vitals History (48h): {vitals['count']} records retrieved")

    # 6. MAR
    mar = requests.get(f"http://127.0.0.1:8010/api/v1/clinical-ai/patient-mar/{pid}", headers=headers).json()
    print(f"[6] MAR History: {mar['total_records']} records ({mar['administered_count']} administered, {mar['missed_count']} missed)")

    print("\n>>> ALL RUNTIME VERIFICATION CHECKS PASSED SUCCESSFULLY! <<<")

if __name__ == "__main__":
    verify()
