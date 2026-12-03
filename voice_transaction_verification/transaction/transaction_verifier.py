from decimal import Decimal, InvalidOperation
from typing import Any


def _normalise_name(value: Any) -> str | None:
    if value is None:
        return None
    return "".join(str(value).split()).casefold()


def _normalise_amount(value: Any) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        return None


def verify_transaction(
    intent: dict,
    bank_form: dict,
) -> dict:
    """
    Compare parsed spoken intent with bank form values.
    This is a consistency check only; it does NOT authorize a transaction.
    """
    comparisons = []
    missing = []
    mismatches = []

    fields = [
        ("recipient", "收款人", _normalise_name),
        ("amount", "金額", _normalise_amount),
    ]

    for key, label, normalise in fields:
        spoken = intent.get(key)
        entered = bank_form.get(key)
        spoken_value = normalise(spoken)
        entered_value = normalise(entered)

        if spoken_value is None:
            missing.append(key)
            comparisons.append({
                "field": key,
                "label": label,
                "spoken": spoken,
                "bank_form": entered,
                "status": "needs_confirmation",
            })
        elif entered_value is None:
            missing.append(key)
            comparisons.append({
                "field": key,
                "label": label,
                "spoken": spoken,
                "bank_form": entered,
                "status": "bank_form_missing",
            })
        elif spoken_value == entered_value:
            comparisons.append({
                "field": key,
                "label": label,
                "spoken": spoken,
                "bank_form": entered,
                "status": "match",
            })
        else:
            mismatches.append(key)
            comparisons.append({
                "field": key,
                "label": label,
                "spoken": spoken,
                "bank_form": entered,
                "status": "mismatch",
            })

    spoken_currency = intent.get("currency")
    form_currency = bank_form.get("currency")
    if spoken_currency and form_currency:
        a = str(spoken_currency).strip().upper()
        b = str(form_currency).strip().upper()
        if a == b:
            comparisons.append({
                "field": "currency",
                "label": "幣別",
                "spoken": spoken_currency,
                "bank_form": form_currency,
                "status": "match",
            })
        else:
            mismatches.append("currency")
            comparisons.append({
                "field": "currency",
                "label": "幣別",
                "spoken": spoken_currency,
                "bank_form": form_currency,
                "status": "mismatch",
            })

    if intent.get("intent") != "transfer":
        overall = "needs_confirmation"
        reason = "語音內容無法確認為明確的轉帳意圖。"
    elif mismatches:
        overall = "mismatch"
        reason = "語音內容與銀行表單至少有一個欄位不一致。"
    elif missing or intent.get("needs_confirmation"):
        overall = "needs_confirmation"
        reason = "部分重要資訊缺失或需要使用者再次確認。"
    else:
        overall = "match"
        reason = "目前可比對欄位一致；這不代表交易已獲授權。"

    return {
        "overall_status": overall,
        "reason": reason,
        "comparisons": comparisons,
        "fields_needing_confirmation": sorted(
            set(missing + intent.get("needs_confirmation", []))
        ),
        "mismatched_fields": sorted(set(mismatches)),
        "transaction_authorized": False,
    }
