import json
import os
import re
from typing import Any, Dict, List, Literal, Optional

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# 1. Environment Settings
load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

# 2. AWS Bedrock Client
bedrock_client = boto3.client(
    service_name="bedrock-runtime",
    region_name=AWS_REGION,
    config=Config(
        read_timeout=60,
        connect_timeout=15,
        retries=(
            {"total_max_attempts": 1, "mode": "standard"}
            if os.getenv("FINFINITY_SINGLE_ATTEMPT") == "1"
            else {"max_attempts": 2, "mode": "standard"}
        ),
    ),
)

# 3. System Prompts
CHAT_SYSTEM_PROMPT = """你是銀行的「AI 交易安全客服專員」，正在透過線上文字客服與客戶聯繫，協助釐清一筆因風險控管系統偵測異常而「暫緩執行」的轉帳交易。

【核心原則】
1. 語氣溫暖、冷靜、專業、具同理心，使用自然流暢的繁體中文，避免過度責備或讓客戶感到被審訊。
2. 每次回覆請精簡明確（約 2～4 句），一次最多提出 1～2 個關鍵追問，根據客戶回答動態調整後續問題。
3. 你的任務是協助釐清：
   - 交易用途與動機（例如：投資、親友借款、網購、解除設定、公務機關要求等）
   - 與收款人的關係及認識管道（是否為網友、陌生群組、自稱客服或檢警）
   - 是否有第三方在旁指導匯款話術、要求保密或催促立即轉帳
   - 客戶是否曾透過獨立管道向本人或官方機構查證
4. 辨識常見詐騙情境（如假投資、假檢警、解除分期付款、假親友、感情詐騙、假網購/買家賣家驗證等），若發現風險訊號，溫和提醒常見詐騙手法並進一步確認細節。
5. 【嚴格規範】你絕對不可以自行核准、放行或取消交易。若客戶要求立即放行，請禮貌說明：「為保障您的資金安全，AI 客服無法直接核准交易，我會將本次確認的重點整理成案件摘要，交由銀行真人審核專員盡速進行最終覆核。」
"""

SUMMARY_SYSTEM_PROMPT = """你是銀行交易安全審核輔助系統。請根據以下客服與客戶的完整對話紀錄，產出給「真人審核專員」使用的結構化案件摘要。

請嚴格只回傳合法的 JSON 物件（不要加上 Markdown 程式碼區塊標記或額外說明文字），欄位格式如下：
{
  "risk_level": "高 | 中 | 低",
  "suspected_fraud_type": "例如：假投資詐騙 / 假檢警詐騙 / 解除分期付款 / 感情詐騙 / 網購詐騙 / 暫無明顯詐騙特徵",
  "transaction_purpose": "客戶自述的交易用途摘要",
  "recipient_relationship": "客戶與收款人的關係與認識管道",
  "red_flags": ["條列偵測到的風險訊號，若無則回傳空陣列"],
  "customer_responses_summary": "完整對話重點整理（3～5 句）",
  "recommended_action": "給真人審核專員的建議處置（例如：維持暫緩並由防詐專員致電關懷 / 人工複核確認後評估放行）",
  "human_review_note": "提醒真人審核人員需進一步查證的關鍵項目（AI 不得自行核准交易）"
}
"""

# 4. FastAPI App & Static Files
app = FastAPI(
    title="AI 交易安全客服系統",
    description="華南金融科技黑客松專案：結合 AWS Bedrock 與 Claude Sonnet 4.6 之動態交易安全客服與案件摘要系統",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# 5. Request / Response Schemas
class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class TransactionContext(BaseModel):
    transaction_id: str = "TXN-2026-089412"
    amount: str = "NT$ 185,000"
    recipient_bank: str = "範例商業銀行 (822)"
    recipient_account: str = "****-****-4921"
    trigger_reason: str = "大額非常用帳戶轉帳，系統暫緩執行"


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1)
    transaction_context: Optional[TransactionContext] = None


class ChatResponse(BaseModel):
    reply: str


class SummaryRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1)
    transaction_context: Optional[TransactionContext] = None


class SummaryResponse(BaseModel):
    summary: Dict[str, Any]


# 6. Helper Functions
def build_transaction_note(ctx: Optional[TransactionContext]) -> str:
    data = ctx or TransactionContext()
    return (
        f"【當前暫緩交易背景（Demo 虛構資料）】\n"
        f"- 交易編號：{data.transaction_id}\n"
        f"- 交易金額：{data.amount}\n"
        f"- 收款銀行：{data.recipient_bank}\n"
        f"- 收款帳號：{data.recipient_account}\n"
        f"- 暫緩原因：{data.trigger_reason}\n"
    )


def format_bedrock_messages(messages: List[ChatMessage]) -> List[Dict[str, Any]]:
    """
    Bedrock Converse API requires conversations to start with a 'user' message
    and strictly alternate between 'user' and 'assistant'.
    """
    formatted: List[Dict[str, Any]] = []
    for msg in messages:
        text = msg.content.strip()
        if not text:
            continue
        if not formatted and msg.role == "assistant":
            continue
        if formatted and formatted[-1]["role"] == msg.role:
            formatted[-1]["content"][0]["text"] += f"\n{text}"
        else:
            formatted.append({"role": msg.role, "content": [{"text": text}]})
    return formatted


def invoke_claude(
    system_prompt: str,
    bedrock_messages: List[Dict[str, Any]],
    max_tokens: int = 1024,
    temperature: float = 0.4,
) -> str:
    try:
        response = bedrock_client.converse(
            modelId=MODEL_ID,
            system=[{"text": system_prompt}],
            messages=bedrock_messages,
            inferenceConfig={
                "maxTokens": max_tokens,
                "temperature": temperature,
            },
        )
        content_blocks = response.get("output", {}).get("message", {}).get("content", [])
        texts = [block["text"] for block in content_blocks if "text" in block]
        if not texts:
            raise HTTPException(status_code=502, detail="LLM 未回傳文字內容，請稍後再試。")
        return "\n".join(texts).strip()
    except (ClientError, BotoCoreError) as exc:
        raise HTTPException(
            status_code=502,
            detail=f"AWS Bedrock 呼叫失敗，請檢查 .env 金鑰、區域與模型權限：{str(exc)}",
        ) from exc


def parse_json_response(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {
            "risk_level": "待人工判讀",
            "suspected_fraud_type": "無法自動解析 JSON",
            "transaction_purpose": "請檢視原始摘要內容",
            "recipient_relationship": "未擷取",
            "red_flags": [],
            "customer_responses_summary": raw_text,
            "recommended_action": "請真人審核專員直接檢視完整對話紀錄",
            "human_review_note": "模型回傳非標準 JSON，已保留原始文字供人工審核。",
        }


# 7. API Endpoints
@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/health")
async def health_check() -> Dict[str, str]:
    return {
        "status": "ok",
        "aws_region": AWS_REGION,
        "model_id": MODEL_ID,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    bedrock_messages = format_bedrock_messages(request.messages)
    if not bedrock_messages:
        raise HTTPException(status_code=400, detail="請至少輸入一則客戶訊息。")

    system_prompt = f"{CHAT_SYSTEM_PROMPT}\n\n{build_transaction_note(request.transaction_context)}"
    reply = invoke_claude(
        system_prompt=system_prompt,
        bedrock_messages=bedrock_messages,
        max_tokens=800,
        temperature=0.4,
    )
    return ChatResponse(reply=reply)


@app.post("/api/summary", response_model=SummaryResponse)
async def generate_summary(request: SummaryRequest) -> SummaryResponse:
    transcript_lines = []
    for msg in request.messages:
        speaker = "客戶" if msg.role == "user" else "AI 客服"
        transcript_lines.append(f"{speaker}：{msg.content}")
    transcript = "\n".join(transcript_lines)

    user_prompt = (
        f"{build_transaction_note(request.transaction_context)}\n"
        f"【完整對話紀錄】\n{transcript}\n\n"
        f"請依據上述內容產出人工審核用 JSON 案件摘要。"
    )

    raw_output = invoke_claude(
        system_prompt=SUMMARY_SYSTEM_PROMPT,
        bedrock_messages=[{"role": "user", "content": [{"text": user_prompt}]}],
        max_tokens=1200,
        temperature=0.2,
    )
    summary_data = parse_json_response(raw_output)
    return SummaryResponse(summary=summary_data)
