from fastapi.testclient import TestClient

from integration import main


TRANSFER = {
    "recipient": "星球道具社",
    "account": "DEMO-0200",
    "amount": "200",
    "currency": "TWD",
    "purpose": "吃飯",
    "intent": "transfer",
    "designated": False,
}


def test_mock_voice_and_support(monkeypatch):
    monkeypatch.setattr(main, "MODE", "mock")
    with TestClient(main.app) as client:
        tx = client.post("/api/transactions", json=TRANSFER)
        assert tx.status_code == 201
        path = "/api/transactions/" + tx.json()["id"]
        for scenario, status in (("match", "match"), ("mismatch", "mismatch"), ("unclear", "needs_confirmation")):
            response = client.post(f"{path}/voice/mock?scenario={scenario}", json={"bank_amount": "42"})
            result = response.json()["verification"]
            assert result["overall_status"] == status
            assert result["transaction_authorized"] is False
            row = next(item for item in result["comparisons"] if item["field"] == "amount")
            assert row["bank_form"] == "200"
        support = client.post(path + "/support", json={"reason": "mismatch", "question": "reason"})
        assert "不一致" in support.json()["reply"]
        assert client.post(path + "/voice", files={"file": ("demo.wav", b"synthetic")}).status_code == 409


def test_live_proxy_reuses_snapshot_and_limits_both_services(monkeypatch):
    monkeypatch.setattr(main, "MODE", "live")
    monkeypatch.setattr(main, "next_cloud_call", 0.0)
    calls = []

    async def mocked_upstream(url, **kwargs):
        calls.append((url, kwargs))
        return {"verification": {"overall_status": "match", "transaction_authorized": False}}

    monkeypatch.setattr(main, "upstream", mocked_upstream)
    with TestClient(main.app) as client:
        tx = client.post("/api/transactions", json=TRANSFER).json()
        path = "/api/transactions/" + tx["id"]
        response = client.post(path + "/voice", data={"bank_amount": "42"}, files={"file": ("demo.wav", b"synthetic")})
        assert response.status_code == 200
        assert calls[0][0] == "http://127.0.0.1:8001/process"
        assert calls[0][1]["data"]["bank_amount"] == "200"
        response = client.post(path + "/support", json={"reason": "mismatch", "question": "reason"})
        assert response.status_code == 429
        assert len(calls) == 1
