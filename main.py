"""FastAPI application that accepts audio uploads and returns transcripts."""

from __future__ import annotations

import webbrowser
import threading
import logging
import os
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from speech import SpeechRecognizer


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

APP_TITLE = "Chinese Speech Recognition API"
MODEL_NAME = os.getenv("WHISPER_MODEL", "base")
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MiB
READ_CHUNK_BYTES = 1024 * 1024  # 1 MiB
ALLOWED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"}

app = FastAPI(
    title=APP_TITLE,
    description="Upload an audio file and receive a Chinese speech-to-text transcript.",
    version="1.0.0",
)

# Set CORS_ORIGINS to a comma-separated list when using a separate frontend.
_default_origins = "http://127.0.0.1:5500,http://localhost:5500"
_cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", _default_origins).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Lazy model loading happens inside SpeechRecognizer on the first upload.
recognizer = SpeechRecognizer(model_name=MODEL_NAME, language="zh")


@app.get("/")
def home() -> dict[str, str]:
    return {
        "message": APP_TITLE,
        "docs": "/docs",
        "transcription_endpoint": "POST /transcribe",
    }


@app.get("/health")
def health() -> dict[str, str]:
    """Basic process health check; it does not load the Whisper model."""
    return {"status": "ok", "model": MODEL_NAME}


@app.post("/transcribe")
def transcribe_audio(file: UploadFile = File(...)) -> dict[str, str]:
    """Receive one audio file and return its recognized text."""
    filename = file.filename or ""
    suffix = Path(filename).suffix.lower()

    if suffix not in ALLOWED_EXTENSIONS:
        file.file.close()
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    temporary_path: str | None = None
    total_bytes = 0

    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temporary_file:
            temporary_path = temporary_file.name

            while True:
                chunk = file.file.read(READ_CHUNK_BYTES)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail="Audio file is too large. Maximum size is 20 MiB.",
                    )

                temporary_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")

        return recognizer.transcribe(temporary_path)

    except HTTPException:
        raise
    except FileNotFoundError:
        logger.exception("Temporary audio file was not available.")
        raise HTTPException(status_code=500, detail="Unable to process uploaded audio.")
    except Exception:
        logger.exception("Speech recognition failed.")
        raise HTTPException(
            status_code=500,
            detail="Speech recognition failed. Check the server log for details.",
        )
    finally:
        file.file.close()
        if temporary_path and os.path.exists(temporary_path):
            try:
                os.remove(temporary_path)
            except OSError:
                logger.warning("Could not remove temporary file: %s", temporary_path)

def open_docs():
    webbrowser.open("http://127.0.0.1:8000/docs")


if __name__ == "__main__":
    import uvicorn

    threading.Timer(2, open_docs).start()

    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )