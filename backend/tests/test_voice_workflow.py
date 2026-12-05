"""Integration coverage for the consented voice draft approval gate."""

from app.api.v1 import voice
from app.services.voice_service import _deterministic_clinical_fallback


def test_text_voice_draft_requires_and_records_doctor_review(client, doctor_headers, monkeypatch):
    # The API can use a local Ollama model in production.  Keep this workflow
    # test deterministic and independent of an external daemon.
    monkeypatch.setattr(voice, "extract_clinical_structure", _deterministic_clinical_fallback)
    patient = client.get("/api/v1/patients", headers=doctor_headers).json()[0]
    draft = client.post(
        "/api/v1/voice/transcript",
        json={
            "patient_id": patient["id"],
            "consent_confirmed": True,
            "input_mode": "LIVE_MICROPHONE",
            "transcript_text": "Patient denies chest pain. Heart rate is 92 and oxygen saturation is 97.",
        },
        headers=doctor_headers,
    )
    assert draft.status_code == 200
    payload = draft.json()
    assert payload["approval_status"] == "PENDING_REVIEW"
    assert "chest pain" in payload["extracted"]["patient_reported"]["negated_symptoms"]

    approved = client.post(
        f"/api/v1/voice/{payload['transcript_id']}/approve",
        json={
            "note_title": "Reviewed voice consultation",
            "note_content": "Patient denies chest pain. HR 92, SpO2 97%. Reviewed and approved by physician.",
            "note_type": "PROGRESS_NOTE",
        },
        headers=doctor_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["saved_note_id"]

    transcripts = client.get(f"/api/v1/voice/patient/{patient['id']}", headers=doctor_headers)
    assert transcripts.status_code == 200
    saved = next(row for row in transcripts.json() if row["id"] == payload["transcript_id"])
    assert saved["approval_status"] == "APPROVED"
    assert saved["saved_note_id"] == approved.json()["saved_note_id"]
