from app.api.v1 import voice
from app.core.security import create_access_token
from app.services.voice_service import _deterministic_clinical_fallback


def test_authenticated_stream_emits_partial_and_persists_final_segments(client, doctor_headers, db_session, monkeypatch):
    patient = client.get("/api/v1/patients", headers=doctor_headers).json()[0]
    user = db_session.query(__import__('app.models.identity', fromlist=['User']).User).filter_by(email="drsharma@anvaya.demo").first()
    token = create_access_token(subject=user.id, extra_claims={"scope": "voice_ws", "patient_id": patient["id"], "consent_confirmed": True, "role": user.role})

    monkeypatch.setattr(voice, "transcribe_audio_bytes", lambda *_args, **_kwargs: {
        "transcript": "patient has chest pain",
        "new_segments": [{"start": 0.0, "end": 1.2, "text": "patient has chest pain", "speaker": "Patient", "speaker_confidence": 0.8}],
        "detected_language": "en", "model_used": "test-stream", "diarization_limitation": "test",
    })
    monkeypatch.setattr(voice, "extract_clinical_structure", _deterministic_clinical_fallback)
    monkeypatch.setattr(voice, "run_voice_to_ml_pipeline", lambda *args, **kwargs: {"models": {}, "features_snapshot": {}})

    with client.websocket_connect(f"/api/v1/voice/ws?token={token}&language=en") as ws:
        assert ws.receive_json()["state"] == "waiting_for_audio"
        ws.send_bytes(b"audio-window")
        assert ws.receive_json()["state"] == "transcribing"
        partial = ws.receive_json()
        assert partial["state"] == "partial_transcript"
        assert partial["transcript"] == "patient has chest pain"
        assert partial["new_segments"][0]["speaker"] == "Patient"
        ws.send_json({"action": "finalize", "transcript": partial["transcript"]})
        assert ws.receive_json()["state"] == "understanding_conversation"
        assert ws.receive_json()["state"] == "running_relevant_models"
        review = ws.receive_json()
        assert review["state"] == "review_required"
        assert review["transcript_id"]

    detail = client.get(f"/api/v1/voice/{review['transcript_id']}", headers=doctor_headers)
    assert detail.status_code == 200
    assert detail.json()["segments"][0]["text"] == "patient has chest pain"
