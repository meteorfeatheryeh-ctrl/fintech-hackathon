import json

import pytest
from fastapi.testclient import TestClient

import main


@pytest.mark.parametrize(
    "spoken,category,detail,entered,overrides,overall,field_status",
    [
        ("與朋友聚餐", "food", "dining", "吃飯", {}, "match", "match"),
        ("與朋友聚餐", "food", None, "吃飯", {}, "match", "match"),
        ("和同伴一起用晚餐", "food", "dining", "吃飯", {}, "match", "match"),
        ("付舞台道具租金", "rent", "stage_prop_rent", "舞台道具租金", {}, "match", "match"),
        ("外送餐費", "food", "meal_delivery", "吃飯", {}, "mismatch", "mismatch"),
        ("餐飲相關", "food", None, "吃飯", {}, "needs_confirmation", "needs_confirmation"),
        ("餐飲相關", "food", None, "吃飯", {"bank_amount": "2000"}, "mismatch", "needs_confirmation"),
        ("吃飯", "food", "dining", "用途未填明", {}, "needs_confirmation", "needs_confirmation"),
        ("吃飯", "rent", "housing_rent", "房租", {}, "needs_confirmation", "needs_confirmation"),
        ("吃飯", "food", "dining", "吃飯", {"bank_recipient": "虛構木星店"}, "mismatch", "match"),
        ("吃飯", "food", "dining", "吃飯", {"bank_currency": "USD"}, "mismatch", "match"),
    ],
)
def test_analyze_text_compares_purpose_using_one_mocked_converse(
    monkeypatch, spoken, category, detail, entered, overrides, overall, field_status
):
    model_output = {
        "purpose": spoken,
        "purpose_category": category,
        "purpose_detail": detail,
        "amount": "200",
        "recipient": "虛構月球店",
        "currency": "TWD",
        "intent": "transfer",
        "needs_confirmation": [],
    }
    calls = []

    class MockRuntime:
        def converse(self, **kwargs):
            calls.append(kwargs)
            return {"output": {"message": {"content": [{"text": json.dumps(model_output)}]}}}

    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "mock-model")
    monkeypatch.setenv("BEDROCK_REQUESTS_PER_MINUTE", "1")
    monkeypatch.setattr(main, "intent_parser", None)
    monkeypatch.setattr("transaction.intent_parser.boto3.client", lambda *args, **kwargs: MockRuntime())
    form = {
        "transcript": f"我要轉新台幣兩百元給虛構月球店，{spoken}。",
        "bank_recipient": "虛構月球店",
        "bank_amount": "200",
        "bank_currency": "TWD",
        "bank_purpose": entered,
        **overrides,
    }
    with TestClient(main.app) as client:
        response = client.post("/analyze-text", json=form)

    assert response.status_code == 200
    assert len(calls) == 1
    result = response.json()
    assert result["transaction_intent"]["purpose"] == spoken
    verification = result["verification"]
    purpose = next(row for row in verification["comparisons"] if row["field"] == "purpose")
    assert purpose["status"] == field_status
    assert verification["overall_status"] == overall
    assert verification["transaction_authorized"] is False
