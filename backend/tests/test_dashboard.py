from datetime import datetime, timedelta

from sqlalchemy import text

from app.api.deps import get_db
from app.core.hospital_time import hospital_zone, utc_day_start
from app.core.security import create_access_token
from app.main import app
from app.models.admission import Admission
from app.models.audit import AuditLog
from app.models.bed import Bed
from app.models.encounter import Encounter
from app.models.identity import User
from app.models.patient import Patient
from seed.dashboard_demo import ALLOWLIST, BATCH, run
from seed.dashboard_demo_correction import demographics, run as correct_registry


def test_dashboard_summary_is_database_backed(client, admin_headers):
    response = client.get("/api/v1/dashboard/summary", headers=admin_headers)

    assert response.status_code == 200
    summary = response.json()
    assert summary["total_beds"] == sum([
        summary["occupied_beds"], summary["available_beds"], summary["reserved_beds"],
        summary["cleaning_beds"], summary["maintenance_beds"], summary["isolation_beds"],
    ])
    assert len(summary["admission_trend"]) == 7
    assert all({"date", "label", "admissions", "discharges"} <= set(day) for day in summary["admission_trend"])
    assert all(0 <= ward["occupancy_pct"] <= 100 for ward in summary["wards"])


def test_dashboard_summary_can_filter_by_branch(client, admin_headers):
    branches = client.get("/api/v1/organization/branches", headers=admin_headers).json()
    response = client.get(
        "/api/v1/dashboard/summary",
        params={"branch_id": branches[0]["id"]},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert all(branch["branch_id"] == branches[0]["id"] for branch in response.json()["branches"])
    assert len(response.json()["branch_options"]) == len(branches)


def test_dashboard_requires_authorization(client):
    path = "/api/v1/dashboard/summary"
    assert client.get(path).status_code == 401
    db = next(app.dependency_overrides[get_db]())
    user = User(username="dashboard-permission-test", email="dashboard-permission-test@example.test",
                hashed_password="!", full_name="Permission Test", role="PATIENT")
    db.add(user)
    db.flush()
    token = create_access_token(subject=user.id, extra_claims={"role": user.role})
    assert client.get(path, headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_demo_batch_lifecycle_and_dashboard_aggregation(client, admin_headers, tmp_path):
    db = next(app.dependency_overrides[get_db]())
    today = datetime.now(hospital_zone()).date()
    now = datetime.combine(today, datetime.min.time(), tzinfo=hospital_zone()) + timedelta(hours=18)
    existing = {p.id for p in db.query(Patient)}
    original_beds = {b.id: (b.status, b.current_admission_id) for b in db.query(Bed)}
    run(db, "seed", now)
    db.flush()
    assert run(db, "seed", now)["existing_batch"]
    manifest = db.query(AuditLog).filter_by(entity_id=BATCH).one().new_state_json
    patients = db.query(Patient).filter(Patient.patient_id.in_(ALLOWLIST)).all()
    assert len(patients) == 70
    assert set(manifest["allowlist"]) == {p.patient_id for p in patients}
    admissions = db.query(Admission).filter(Admission.id.in_(manifest["records"]["admissions"])).all()
    for admission in admissions:
        encounter = db.get(Encounter, admission.encounter_id)
        bed = db.get(Bed, admission.assigned_bed_id)
        assert admission.patient_id == encounter.patient_id
        assert admission.branch_id == encounter.branch_id == bed.branch_id
        assert original_beds[bed.id] == ("AVAILABLE", None)
        if admission.status == "ACTIVE":
            assert (bed.status, bed.current_admission_id) == ("OCCUPIED", admission.id)
        else:
            assert admission.admitted_at < admission.discharged_at
    overlaps = db.execute(text("""
        SELECT count(*) FROM admissions a JOIN admissions b
        ON a.assigned_bed_id = b.assigned_bed_id AND a.id <> b.id
        AND a.admitted_at < coalesce(b.discharged_at, 'infinity')
        AND b.admitted_at < coalesce(a.discharged_at, 'infinity')
        WHERE a.id = ANY(:ids) AND b.status <> 'CANCELLED'
    """), {"ids": manifest["records"]["admissions"]}).scalar_one()
    assert overlaps == 0
    first = next(patient for patient in patients if patient.patient_id == ALLOWLIST[0])
    before = demographics(first)
    backup = tmp_path / "registry.json"
    assert correct_registry(db, "apply", backup)["modified"] == 70
    db.flush()
    assert backup.is_file()
    assert correct_registry(db, "apply")["modified"] == 0
    registry = "/api/v1/patients"
    match = client.get(registry, headers=admin_headers, params={"q": "Vedant Jagtap"}).json()
    assert len(match) == 1
    row = match[0]
    assert row["id"] == first.id and row["is_synthetic"]
    assert row["mobile"] == "DEMO-TEL-001"
    assert row["current_status"] == "DISCHARGED" and row["patient_type"] == "INPATIENT"
    match = client.get(registry, headers=admin_headers, params={
        "q": "DEMO-TEL-001", "branch_id": first.registered_branch_id,
        "registered_from": row["registration_date"], "registered_to": row["registration_date"],
    }).json()
    assert [p["id"] for p in match] == [first.id]
    admitted = client.get(registry, headers=admin_headers, params={
        "q": "DEMO-DB70-", "status_filter": "ADMITTED", "limit": 1, "sort_by": "admission_date",
    }).json()
    assert len(admitted) == 1 and admitted[0]["current_status"] == "ADMITTED"
    outpatients = client.get(registry, headers=admin_headers, params={
        "q": "DEMO-DB70-", "status_filter": "OUTPATIENT",
    }).json()
    assert outpatients == []
    detail = client.get(f"{registry}/{first.id}", headers=admin_headers).json()
    assert detail["patient_id"] == ALLOWLIST[0]
    assert correct_registry(db, "rollback")["restored"] == 70
    db.flush()
    db.expire_all()
    assert demographics(first) == before
    path = "/api/v1/dashboard/summary"
    for branch_id in [None, *(p.registered_branch_id for p in patients[:3])]:
        result = client.get(path, headers=admin_headers, params={"branch_id": branch_id} if branch_id else {})
        assert result.status_code == 200
        summary = result.json()
        scope = db.query(Admission)
        bed_scope = db.query(Bed)
        if branch_id:
            scope = scope.filter_by(branch_id=branch_id)
            bed_scope = bed_scope.filter_by(branch_id=branch_id)
        for i, row in enumerate(summary["admission_trend"]):
            day = today - timedelta(days=6 - i)
            assert row["date"] == day.isoformat()
            start, end = utc_day_start(day), utc_day_start(day + timedelta(days=1))
            for metric, column in (("admissions", Admission.admitted_at), ("discharges", Admission.discharged_at)):
                assert row[metric] == scope.filter(column >= start, column < end).count()
        for status in ("available", "occupied", "reserved", "cleaning", "maintenance", "isolation"):
            assert summary[f"{status}_beds"] == bed_scope.filter_by(status=status.upper()).count()
    assert run(db, "rollback")["rolled_back"]
    db.flush()
    db.expire_all()
    assert {p.id for p in db.query(Patient)} == existing
    assert {b.id: (b.status, b.current_admission_id) for b in db.query(Bed)} == original_beds
    assert run(db, "rollback")["rolled_back"]


def test_empty_branch_trend_keeps_seven_dates(client, admin_headers):
    response = client.get("/api/v1/dashboard/summary", params={"branch_id": "missing"}, headers=admin_headers)
    assert response.status_code == 200
    assert len(response.json()["admission_trend"]) == 7
    assert all(day["admissions"] == day["discharges"] == 0 for day in response.json()["admission_trend"])
