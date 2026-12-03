from transaction.transaction_verifier import verify_transaction


def test_matching_recipient_and_amount():
    intent = {
        "intent": "transfer",
        "recipient": "葉臣宇",
        "amount": 1000000,
        "currency": None,
        "needs_confirmation": [],
    }
    form = {"recipient": "葉臣宇", "amount": "1000000", "currency": "TWD"}
    result = verify_transaction(intent, form)
    assert result["overall_status"] == "match"
    assert result["transaction_authorized"] is False


def test_amount_mismatch():
    intent = {
        "intent": "transfer",
        "recipient": "葉臣宇",
        "amount": 1000000,
        "currency": None,
        "needs_confirmation": [],
    }
    form = {"recipient": "葉臣宇", "amount": "100000", "currency": "TWD"}
    result = verify_transaction(intent, form)
    assert result["overall_status"] == "mismatch"
    assert "amount" in result["mismatched_fields"]


def test_missing_recipient_needs_confirmation():
    intent = {
        "intent": "transfer",
        "recipient": None,
        "amount": 1000000,
        "currency": None,
        "needs_confirmation": ["recipient"],
    }
    form = {"recipient": "葉臣宇", "amount": "1000000", "currency": "TWD"}
    result = verify_transaction(intent, form)
    assert result["overall_status"] == "needs_confirmation"
