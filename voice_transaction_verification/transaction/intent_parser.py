import json
import os
import re
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError


class IntentParserError(RuntimeError):
    pass


class TransactionIntentParser:
    """Extract transfer intent from a transcript with Amazon Bedrock Claude."""

    def __init__(self):
        self.region = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
        self.model_id = os.getenv(
            "BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6"
        )
        self.client = boto3.client("bedrock-runtime", region_name=self.region)

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            start, end = cleaned.find("{"), cleaned.rfind("}")
            if start < 0 or end <= start:
                raise IntentParserError("Claude did not return valid JSON.")
            try:
                data = json.loads(cleaned[start:end + 1])
            except json.JSONDecodeError as exc:
                raise IntentParserError("Claude returned malformed JSON.") from exc

        if not isinstance(data, dict):
            raise IntentParserError("Claude response must be a JSON object.")
        return data

    def parse(self, transcript: str) -> dict[str, Any]:
        if not transcript or not transcript.strip():
            raise ValueError("Transcript is empty.")

        prompt = f"""
你是銀行語音轉帳意圖的資料抽取器。請只根據提供的逐字稿抽取資訊，不可猜測或補造姓名、金額、帳號。
逐字稿可能有語音辨識錯字；如果無法確定欄位，請填 null，並在 needs_confirmation 中列出欄位。
請只輸出 JSON，不要 Markdown，不要解釋。

JSON 格式：
{{
  "intent": "transfer 或 other 或 unclear",
  "sender": "付款人姓名或 null",
  "recipient": "收款人姓名或 null",
  "amount": 數字或 null,
  "currency": "TWD、USD 等幣別或 null",
  "account_number": "收款帳號或 null",
  "needs_confirmation": ["需要使用者確認的欄位"],
  "notes": "簡短說明或空字串"
}}

規則：
1. 「匯」、「轉帳」、「轉給」等語意可判斷為 transfer。
2. 中文數字金額請轉成阿拉伯數字，例如「一百萬」= 1000000。
3. 不要把人名的諧音錯字自行改成看似合理的人名；保留辨識文字能支持的內容，無法判斷就填 null。
4. 若逐字稿未明確提到幣別，currency 填 null。
5. amount 必須是純數字，不要加逗號或貨幣符號。
6. 如果重要資訊可能受 Whisper 錯字影響，請列入 needs_confirmation。

逐字稿：
{transcript}
"""

        try:
            response = self.client.converse(
                modelId=self.model_id,
                messages=[
                    {
                        "role": "user",
                        "content": [{"text": prompt}],
                    }
                ],
                inferenceConfig={
                    "temperature": 0,
                    "maxTokens": 700,
                },
            )
            content = response["output"]["message"]["content"]
            answer = "".join(item.get("text", "") for item in content)
            data = self._extract_json(answer)
        except (BotoCoreError, ClientError, KeyError, TypeError) as exc:
            raise IntentParserError(
                f"Bedrock request failed: {exc}"
            ) from exc

        allowed_intents = {"transfer", "other", "unclear"}
        if data.get("intent") not in allowed_intents:
            data["intent"] = "unclear"

        amount = data.get("amount")
        if amount is not None:
            try:
                amount = float(amount)
                if not amount >= 0:
                    amount = None
            except (TypeError, ValueError):
                amount = None
        data["amount"] = amount

        for key in ("sender", "recipient", "currency", "account_number"):
            value = data.get(key)
            if value is not None:
                data[key] = str(value).strip() or None

        if not isinstance(data.get("needs_confirmation"), list):
            data["needs_confirmation"] = []
        if not isinstance(data.get("notes"), str):
            data["notes"] = ""

        return data
