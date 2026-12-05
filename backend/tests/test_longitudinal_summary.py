import io
import json
from urllib.error import URLError


def test_longitudinal_summary_checks_permissions_and_resolves_sources(client, doctor_headers, reception_headers, monkeypatch):
    from app.services import longitudinal_summary

    patient = client.get("/api/v1/patients?status_filter=ADMITTED", headers=doctor_headers).json()[0]
    url = f"/api/v1/clinical-ai/longitudinal-summary/{patient['id']}"
    assert client.post(url, headers=reception_headers).status_code == 403
    assert client.post("/api/v1/clinical-ai/longitudinal-summary/no-such-patient", headers=doctor_headers).status_code == 404

    def reply(request, **kwargs):
        sources = json.loads(json.loads(request.data)["messages"][-1]["content"])
        assert sources["1"]["category"] == "Admission"
        return io.BytesIO(json.dumps({"message": {"content": '{"ids":["1","1"]}'}}).encode())

    monkeypatch.setattr(longitudinal_summary.urllib.request, "urlopen", reply)
    response = client.post(url, headers=doctor_headers)
    assert response.status_code == 200
    assert len(response.json()["highlights"]) == 1
    assert response.json()["highlights"][0]["reference"]

    monkeypatch.setattr(longitudinal_summary.urllib.request, "urlopen", lambda *args, **kwargs: io.BytesIO(json.dumps({"message": {"content": '{"ids":["9999"]}'}}).encode()))
    assert client.post(url, headers=doctor_headers).status_code == 502

    def unavailable(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(longitudinal_summary.urllib.request, "urlopen", unavailable)
    assert client.post(url, headers=doctor_headers).status_code == 503
