import logging
import os
import tempfile
from pathlib import Path
from threading import Lock
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from speech.recognizer import SpeechRecognizer
from transaction.intent_parser import (
    IntentParserError,
    IntentRateLimitError,
    TransactionIntentParser,
)
from transaction.transaction_verifier import verify_transaction

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Voice Transaction Verification API",
    description=(
        "Whisper speech recognition + Claude transaction intent parsing "
        "+ bank form consistency verification. This API does not authorize transfers."
    ),
    version="1.0.0",
)

origins = [
    item.strip()
    for item in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500",
    ).split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_MB", "20")) * 1024 * 1024
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", "zh")

recognizer = SpeechRecognizer(
    model_name=WHISPER_MODEL,
    language=WHISPER_LANGUAGE,
)
intent_parser = None
intent_parser_lock = Lock()


def get_intent_parser():
    global intent_parser
    with intent_parser_lock:
        if intent_parser is None:
            intent_parser = TransactionIntentParser()
        return intent_parser


class AnalyzeTextRequest(BaseModel):
    transcript: str
    bank_recipient: str
    bank_amount: str
    bank_currency: str = "TWD"
    bank_purpose: Optional[str] = None
    bank_transaction_type: str = "transfer"


@app.get("/")
def home():
    return {
        "message": "Voice Transaction Verification API is running.",
        "docs": "http://127.0.0.1:8000/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


async def save_upload_to_temp(file: UploadFile) -> str:
    suffix = Path(file.filename or "recording.wav").suffix.lower()
    if suffix not in SpeechRecognizer.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format: {suffix}",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded audio is empty.")
    if len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Audio exceeds {MAX_AUDIO_BYTES // (1024 * 1024)} MB limit.",
        )

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=suffix, delete=False
        ) as temp_file:
            temp_file.write(content)
            temp_path = temp_file.name
        return temp_path
    except Exception:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        raise


async def transcribe_upload(file: UploadFile) -> dict:
    temp_path = await save_upload_to_temp(file)
    try:
        result = await run_in_threadpool(recognizer.transcribe, temp_path)
        if not result.get("transcript", "").strip():
            raise HTTPException(
                status_code=422,
                detail="No speech could be recognised in the audio.",
            )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Speech recognition failed.")
        raise HTTPException(
            status_code=500,
            detail=f"Speech recognition failed: {exc}",
        ) from exc
    finally:
        try:
            os.remove(temp_path)
        except OSError:
            logger.warning("Could not remove temporary audio file: %s", temp_path)


async def analyze_transcript(transcript: str, bank_form: dict) -> dict:
    if not transcript.strip() or len(transcript) > 2000:
        raise HTTPException(status_code=422, detail="逐字稿須有文字且不得超過 2000 字。")
    try:
        parser = await run_in_threadpool(get_intent_parser)
        parsed = await run_in_threadpool(parser.parse, transcript)
    except IntentRateLimitError as exc:
        raise HTTPException(
            status_code=429, detail="分析呼叫已達上限，請稍後再試。"
        ) from exc
    except IntentParserError as exc:
        logger.warning("Transaction intent parsing failed.")
        raise HTTPException(
            status_code=502,
            detail="意圖分析服務暫時無法完成比對。",
        ) from exc
    except Exception as exc:
        logger.error("Unexpected intent parsing error.")
        raise HTTPException(
            status_code=500,
            detail="意圖分析服務暫時無法完成比對。",
        ) from exc

    verification = verify_transaction(parsed, bank_form)
    return {
        "transcript": transcript,
        "transaction_intent": parsed,
        "bank_form": bank_form,
        "verification": verification,
    }


@app.post("/transcribe")
async def transcribe(file: UploadFile = File(...)):
    """Audio -> transcript only."""
    return await transcribe_upload(file)


@app.post("/analyze-text")
async def analyze_text(request: AnalyzeTextRequest):
    """Transcript text + bank form -> parsed intent + verification."""
    bank_form = {
        "recipient": request.bank_recipient,
        "amount": request.bank_amount,
        "currency": request.bank_currency,
        "purpose": request.bank_purpose,
        "intent": request.bank_transaction_type,
    }
    return await analyze_transcript(request.transcript, bank_form)


@app.post("/process")
async def process_transaction(
    file: UploadFile = File(...),
    bank_recipient: str = Form(...),
    bank_amount: str = Form(...),
    bank_currency: str = Form("TWD"),
    bank_purpose: Optional[str] = Form(None),
    bank_transaction_type: str = Form("transfer"),
):
    """
    Full pipeline:
    audio -> Whisper -> Claude intent parsing -> bank form verification.
    """
    transcription = await transcribe_upload(file)
    bank_form = {
        "recipient": bank_recipient,
        "amount": bank_amount,
        "currency": bank_currency,
        "purpose": bank_purpose,
        "intent": bank_transaction_type,
    }
    result = await analyze_transcript(
        transcription["transcript"],
        bank_form,
    )
    result["language"] = transcription.get("language", "zh")
    result["speech_status"] = transcription.get("status", "success")
    return result


if __name__ == "__main__":
    import threading
    import webbrowser
    import uvicorn

    docs_url = "http://127.0.0.1:8000/docs"
    print(f"\nAPI 文件網址：{docs_url}\n")
    threading.Timer(1.5, lambda: webbrowser.open(docs_url)).start()
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
