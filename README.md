<<<<<<< HEAD
# AI Transaction Security Customer Service

華南金融科技黑客松專案：**AI 智慧交易安全客服**。

透過動態多輪對話釐清異常交易用途與潛在詐騙風險，並自動產出結構化 JSON 案件摘要交由真人審核專員覆核。
> **重要原則**：AI 不會自行核准或放行任何交易，最終決策一律由真人審核人員執行。

## Features

- AI-powered customer service（銀行金融科技風格互動介面，支援桌面與手機 RWD）
- Dynamic LLM conversation（多輪對話記憶與動態追問）
- Fraud scenario identification（詐騙情境辨識：假投資、假檢警、解除分期付款等）
- Transaction intent investigation（交易用途與收款人關係釐清）
- Automatic case summary generation（一鍵生成結構化 JSON 案件摘要）
- Human review support（人工覆核檢視視窗與一鍵複製 JSON）

## Tech Stack

- **Backend**: Python + FastAPI
- **Frontend**: HTML + CSS + JavaScript
- **LLM**: AWS Bedrock + Claude Sonnet 4.6 (`us.anthropic.claude-sonnet-4-6`)

## Project Structure

```text
ai_customer_service/
├── app/
│   ├── __init__.py
│   ├── main.py
│   └── static/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Installation & Run

### Windows PowerShell

```powershell
# 1. 建立虛擬環境
python -m venv .venv

# 2. 啟動虛擬環境
.venv\Scripts\Activate.ps1

# 3. 安裝套件
python -m pip install -r requirements.txt

# 4. 建立環境變數檔並填入你的 AWS Bedrock API Key
Copy-Item .env.example .env

# 5. 啟動網站
uvicorn app.main:app --reload
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

啟動後開啟瀏覽器前往：`http://127.0.0.1:8000`

> 若你已透過 AWS CLI 設定好 IAM Credentials，也可以不使用 `AWS_BEARER_TOKEN_BEDROCK`，讓 `boto3` 自動讀取本機 AWS 憑證。

## Push to GitHub

推送前請先執行 `git status`，確認 `.env` **沒有**出現在待推送清單中（`.gitignore` 已預設排除 `.env`）。

```powershell
git init
git add .
git status
git commit -m "Add AI customer service module"
git branch -M main
git remote add origin <你的GitHub網址>
git push -u origin main
```

## Current Scope & Notes

1. 目前版本的對話歷史僅儲存在前端瀏覽器記憶體中，重新整理頁面即會清空；案件摘要亦尚未串接銀行資料庫。
2. 正式部署前須補齊身份驗證、案件權限、稽核紀錄、個資保護與真人審核簽核流程。黑客松 Demo 請使用虛構交易資料。
=======
# Chinese Speech Recognition Module

A reusable Chinese speech-to-text module powered by the locally running OpenAI Whisper model. It can be called directly from Python or through a FastAPI audio-upload endpoint.

## What this module does

- Accepts local audio files in Python.
- Accepts uploaded audio files through `POST /transcribe`.
- Transcribes Mandarin Chinese with Whisper (`language="zh"`).
- Returns a consistent JSON-style result.
- Loads the Whisper model only when the first transcription is requested, then reuses it.

This module performs speech-to-text only. It does not verify a speaker's identity, detect voice cloning/replay attacks, parse transaction details, or authorize bank transfers.

## Requirements

- Python 3.11 or later is recommended.
- FFmpeg must be installed and available on `PATH`.
- An internet connection is needed the first time a Whisper model is downloaded.

Whisper and PyTorch are installed as Python dependencies. On Windows, use a Python version supported by the current PyTorch release. See the official installation references below.

## Windows installation

Open PowerShell in the project root (the folder containing `requirements.txt`).

Check Python:

```powershell
python --version
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the Python dependencies:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install FFmpeg separately, then open a new terminal and confirm it is available:

```powershell
ffmpeg -version
```

For example, on Windows you can install FFmpeg with `winget install Gyan.FFmpeg` if that package is available in your environment.

## Python usage

From the project root:

```python
from speech import SpeechRecognizer

recognizer = SpeechRecognizer(model_name="base", language="zh")
result = recognizer.transcribe("recording.wav")

print(result["transcript"])
```

The first call downloads/loads the selected model. Later calls using the same `SpeechRecognizer` instance reuse it.

Run the included example from the project root:

```powershell
python -m examples.sample_usage recording.wav
```

Choose a larger model if your computer has enough memory and processing power:

```powershell
python -m examples.sample_usage recording.wav --model small
```

Available model choices in this project: `tiny`, `base`, `small`, `medium`, `large`.

## Start the API

From the project root, with the virtual environment activated:

```powershell
python -m uvicorn main:app --reload
```

Open the interactive API documentation:

- http://127.0.0.1:8000/docs

Available endpoints:

- `GET /` — API information.
- `GET /health` — process health check (does not load Whisper).
- `POST /transcribe` — upload one audio file. The multipart form field must be named `file`.

Supported file extensions: `.wav`, `.mp3`, `.m4a`, `.flac`, `.ogg`, `.webm`.
Maximum upload size: 20 MiB.

Example response:

```json
{
  "transcript": "我要匯款三萬元給王小明",
  "language": "zh",
  "status": "success"
}
```

Possible status values:

- `success` — text was recognized.
- `empty_transcript` — the file was processed but no text was returned.

For a separate local frontend, the default CORS origins are `http://127.0.0.1:5500` and `http://localhost:5500`. Set `CORS_ORIGINS` to a comma-separated list of allowed frontend origins when needed. Do not use an unrestricted wildcard for a deployed service.

## Run tests

From the project root:

```powershell
python -m pytest tests -v
```

The tests mock Whisper, so they do not download a model or require a real recording. A separate manual test with a real audio file is still required to verify the local FFmpeg/Whisper installation.

## Integration contract for other modules

Call the Python interface:

```python
from speech import SpeechRecognizer

recognizer = SpeechRecognizer()
result = recognizer.transcribe("recording.wav")
transcript = result["transcript"]
```

Or upload an audio file to `POST /transcribe` and read the `transcript` field from the JSON response. The returned transcript can then be passed to a separate transaction-intent parser.

## Official references

- Whisper: https://github.com/openai/whisper
- PyTorch installation: https://pytorch.org/get-started/locally/
- FFmpeg: https://ffmpeg.org/
>>>>>>> 888847b4a6bbd5b5c5a30a317104e614879c4dfa

## Finfinity 整合網銀

跨模組 Demo 的啟動方式、操作案例和 API 契約見 [整合說明](integration/README.md)。
