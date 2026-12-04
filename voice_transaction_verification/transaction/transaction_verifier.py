from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .purpose import PURPOSES, purpose_from_text


def _normalise_name(value: Any) -> str | None:
    if value is None:
        return None
    return "".join(str(value).split()).casefold() or None


def _normalise_amount(value: Any) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        amount = Decimal(str(value).replace(",", "").replace("$", "").strip())
        return amount if amount.is_finite() and amount > 0 else None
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

    if "intent" in bank_form:
        fields.append(("intent", "交易類型", _normalise_name))

    pending = intent.get("needs_confirmation", [])
    if intent.get("currency") or "currency" in pending:
        fields.append(("currency", "幣別", _normalise_name))
    for key, label, normalise in fields:
        spoken = intent.get(key)
        entered = bank_form.get(key)
        spoken_value = normalise(spoken)
        entered_value = normalise(entered)

        if spoken_value is None or key in pending or (key == "intent" and spoken == "unclear"):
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

    if "purpose" in bank_form:
        spoken = intent.get("purpose")
        entered = bank_form.get("purpose")
        spoken_category = intent.get("purpose_category", "unknown")
        spoken_detail = intent.get("purpose_detail")
        known_category, known_detail = purpose_from_text(spoken or "")
        form_category, form_detail = purpose_from_text(entered or "")
        if not entered or not entered.strip():
            status = "bank_form_missing"
        elif (
            not spoken
            or "purpose" in pending
            or spoken_detail not in PURPOSES
            or PURPOSES[spoken_detail][0] != spoken_category
            or not form_detail
            or (known_detail and (known_category, known_detail) != (spoken_category, spoken_detail))
        ):
            status = "needs_confirmation"
        elif spoken_detail == form_detail:
            status = "match"
        else:
            status = "mismatch"

        if status == "mismatch":
            mismatches.append("purpose")
        elif status != "match":
            missing.append("purpose")
        comparisons.append({
            "field": "purpose",
            "label": "交易目的",
            "spoken": spoken,
            "bank_form": entered,
            "spoken_category": spoken_category,
            "spoken_detail": spoken_detail,
            "bank_form_category": form_category,
            "bank_form_detail": form_detail,
            "status": status,
        })

    if mismatches:
        overall = "mismatch"
        reason = "語音內容與銀行表單至少有一個欄位不一致。"
    elif missing or pending or intent.get("intent") != "transfer":
        overall = "needs_confirmation"
        reason = "部分重要資訊缺失或需要使用者再次確認。"
    else:
        overall = "match"
        reason = "目前可比對欄位一致；這不代表交易已獲授權。"

    return {
        "overall_status": overall,
        "intent_anomaly": {"match": False, "mismatch": True}.get(overall),
        "reason": reason,
        "comparisons": comparisons,
        "fields_needing_confirmation": sorted(
            set(missing + intent.get("needs_confirmation", []))
        ),
        "mismatched_fields": sorted(set(mismatches)),
        "transaction_authorized": False,
    }
