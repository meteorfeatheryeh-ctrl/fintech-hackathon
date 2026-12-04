"""Local Finfinity demo. Only a loopback service and fictional transactions."""
import os
from collections import OrderedDict
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from voice_transaction_verification.transaction.purpose import purpose_from_text
from voice_transaction_verification.transaction.transaction_verifier import verify_transaction

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).parent / "static"
MODE = os.getenv("FINFINITY_MODE", "mock")
if MODE not in {"mock", "live"}:
    raise ValueError("FINFINITY_MODE must be mock or live")

PAYEE_HIGH = int(os.getenv("FINFINITY_PAYEE_THRESHOLD", "70"))
if not 1 <= PAYEE_HIGH <= 100:
    raise ValueError("FINFINITY_PAYEE_THRESHOLD must be between 1 and 100")

cloud_busy = False
next_cloud_call = 0.0

app = FastAPI(title="Finfinity 模擬網銀")
app.mount("/assets", StaticFiles(directory=STATIC), name="assets")
# A single local worker owns this bounded, in-memory demo store.
transactions = OrderedDict()


class Transfer(BaseModel):
    recipient: str = Field(min_length=1, max_length=48, pattern=r"^\S(?:.*\S)?$")
    account: str = Field(pattern=r"^DEMO-[0-9]{4}$")
    amount: str = Field(pattern=r"^(?:[1-9][0-9]{0,5})(?:\.[0-9]{1,2})?$")
    currency: Literal["TWD", "USD"]
    purpose: str = Field(min_length=1, max_length=80, pattern=r"^\S(?:.*\S)?$")
    intent: Literal["transfer"]
    designated: bool


@app.get("/")
def homepage():
    return FileResponse(STATIC / "index.html")


@app.get("/prototypes/nfc")
def nfc():
    return FileResponse(ROOT / "index.html")


@app.get("/prototypes/payee")
def payee():
    return FileResponse(ROOT / "account-risk-analyzer.html")


@app.get("/prototypes/integration/static/account-risk.js")
def payee_script():
    return FileResponse(STATIC / "account-risk.js")


@app.get("/api/config")
def config():
    return {"mode": MODE, "policy": {"payee_high": PAYEE_HIGH}}


@app.post("/api/transactions", status_code=201)
async def create_transfer(transfer: Transfer):
    tx_id = uuid4()
    transactions[tx_id] = transfer
    if len(transactions) > 100:
        transactions.popitem(last=False)
    return {"id": tx_id, **transfer.model_dump()}


def get_transfer(tx_id: UUID):
    transfer = transactions.get(tx_id)
    if transfer is None:
        raise HTTPException(404, "交易已過期，請重新填寫。")
    return transfer


@app.get("/api/transactions/{tx_id}/risk")
def risk(tx_id: UUID):
    from .risk import score_models
    return score_models(get_transfer(tx_id))


@app.post("/api/transactions/{tx_id}/voice/mock")
async def mock_voice(tx_id: UUID, scenario: Literal["match", "mismatch", "unclear"]):
    if MODE != "mock":
        raise HTTPException(409, "目前使用真實語音 API。")
    bank = get_transfer(tx_id).model_dump()
    category, detail = purpose_from_text(bank["purpose"])
    spoken = "與朋友聚餐" if detail == "dining" else bank["purpose"]
    amount = bank["amount"] if scenario == "match" else "2000"
    if scenario == "mismatch" and bank["amount"] in {"2000", "2000.0", "2000.00"}:
        amount = "200"
    transcript = f"我要轉 {bank['currency']} {amount} 元給{bank['recipient']}，{spoken}。"
    intent = {**bank, "purpose": spoken, "purpose_category": category, "purpose_detail": detail, "amount": amount}
    if scenario == "unclear":
        transcript = f"想轉一筆給{bank['recipient']}，金額和用途還沒決定。"
        intent.update(amount=None, purpose=None, purpose_category="unknown", purpose_detail=None)
        intent["needs_confirmation"] = ["amount", "purpose"]
    intent = {key: value for key, value in intent.items() if key not in {"account", "designated"}}
    return {"transcript": transcript, "transaction_intent": intent, "verification": verify_transaction(intent, bank)}


@app.post("/api/transactions/{tx_id}/voice")
async def live_voice(tx_id: UUID, file: UploadFile = File(...)):
    if MODE != "live":
        raise HTTPException(409, "目前為 Mock 模式。")
    transfer = get_transfer(tx_id)
    audio = await file.read(20 * 1024 * 1024 + 1)
    if not audio or len(audio) > 20 * 1024 * 1024:
        raise HTTPException(400, "請選擇 20 MB 以下的合成音檔。")
    form = {f"bank_{key}": value for key, value in transfer.model_dump().items()
            if key in {"recipient", "amount", "currency", "purpose"}}
    form["bank_transaction_type"] = transfer.intent
    return await limited_upstream("http://127.0.0.1:8001/process", data=form, files={
        "file": (file.filename or "synthetic.wav", audio, file.content_type or "application/octet-stream")
    })


class HelpRequest(BaseModel):
    reason: Literal["mismatch", "needs_confirmation", "voice_error", "held", "nfc"]
    question: Literal["reason", "next"]


HELP = {
    "mismatch": "口述和表單至少一個欄位不一致，請核對轉帳明細。",
    "needs_confirmation": "目前資訊不足，請把金額、收款人與用途再說清楚。",
    "voice_error": "語音服務暫時無法完成比對，這筆交易仍需要確認。",
    "held": "此筆非約定轉帳觸發暫定高風險規則，請暫停並安排人工確認。",
    "nfc": "此環節是 NFC 展示，可在展示裝置感應，或使用明確標示的模擬模式。",
}


@app.post("/api/transactions/{tx_id}/support")
async def support(tx_id: UUID, request: HelpRequest):
    transfer = get_transfer(tx_id)
    reason = HELP[request.reason]
    if MODE == "mock":
        return {"reply": reason if request.question == "reason" else "先核對交易資料，再回交易流程重新確認；仍有疑問時可轉介人工協助。"}
    question = "為什麼這筆交易需要確認？" if request.question == "reason" else "我接下來可以怎麼做？"
    return await limited_upstream("http://127.0.0.1:8002/api/chat", json={
        "messages": [{"role": "user", "content": question}],
        "transaction_context": {
            "transaction_id": str(tx_id),
            "amount": f"{transfer.currency} {transfer.amount}",
            "recipient_bank": "Finfinity 虛構收款帳戶",
            "recipient_account": "****-" + transfer.account[-2:],
            "trigger_reason": reason,
        },
    })


async def limited_upstream(url, **kwargs):
    global cloud_busy, next_cloud_call
    if cloud_busy or monotonic() < next_cloud_call:
        raise HTTPException(429, "共用 Bedrock 冷卻中，請等待上一筆完成後至少 65 秒。")
    cloud_busy = True
    try:
        return await upstream(url, **kwargs)
    finally:
        next_cloud_call = monotonic() + 65
        cloud_busy = False


async def upstream(url, **kwargs):
    try:
        async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
            result = await client.post(url, **kwargs)
        if result.status_code == 429:
            raise HTTPException(429, "已達呼叫上限，請稍後再試。")
        if result.status_code in {400, 413, 422}:
            raise HTTPException(422, "輸入無法處理，請確認合成音檔格式與內容。")
        result.raise_for_status()
        data = result.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid service response")
        return data
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "服務逾時，請重新確認或使用客服。") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "服務未完成處理，請確認本機服務狀態。") from exc
