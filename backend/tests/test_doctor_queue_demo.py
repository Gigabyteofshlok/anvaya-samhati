from app.api.deps import get_db
from app.main import app
from app.models.phase5 import Invoice
from seed.dashboard_demo import run as create_source
from seed.doctor_queue_demo import run


def test_six_demo_admissions_are_ranked_and_idempotent(client, admin_headers):
    db = next(app.dependency_overrides[get_db]())
    create_source(db, "seed")
    db.flush()
    invoices = db.query(Invoice).count()
    assert run(db)["patients"] == 6
    db.flush()
    assert run(db)["existing_batch"]
    assert db.query(Invoice).count() == invoices
    result = client.get("/api/v1/clinical/overview?limit=6", headers=admin_headers)
    assert result.status_code == 200, result.text
    patients = result.json()["patients"]
    assert patients[0]["patient_code"] == "DEMO-DB70-068"
    assert [p["acuity"] for p in patients] == ["CRITICAL", "SERIOUS", "SERIOUS", "STABLE", "STABLE", "STABLE"]
    assert len({p["patient_code"] for p in patients}) == 6
    assert all(p["latest_vitals"] and p["pending_review_count"] for p in patients)
    page = client.get("/api/v1/clinical/overview?limit=1&offset=2", headers=admin_headers).json()
    assert page["patients"] == patients[2:3]
