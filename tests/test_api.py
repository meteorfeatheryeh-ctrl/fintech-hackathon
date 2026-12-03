from fastapi.testclient import TestClient

import main


client = TestClient(main.app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_transcribe_endpoint_returns_transcript(monkeypatch) -> None:
    expected = {
        "transcript": "我要匯款三萬元給王小明",
        "language": "zh",
        "status": "success",
    }

    def fake_transcribe(audio_path: str) -> dict[str, str]:
        return expected

    monkeypatch.setattr(main.recognizer, "transcribe", fake_transcribe)
    response = client.post(
        "/transcribe",
        files={"file": ("sample.wav", b"fake audio bytes", "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json() == expected


def test_transcribe_endpoint_rejects_unsupported_extension() -> None:
    response = client.post(
        "/transcribe",
        files={"file": ("notes.txt", b"not audio", "text/plain")},
    )

    assert response.status_code == 400


def test_transcribe_endpoint_rejects_empty_upload() -> None:
    response = client.post(
        "/transcribe",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )

    assert response.status_code == 400
