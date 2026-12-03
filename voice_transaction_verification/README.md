# Voice Transaction Verification API

Pipeline:
1. Upload audio.
2. Local Whisper converts speech to text.
3. Claude on Amazon Bedrock extracts transfer intent as JSON.
4. The verifier compares the parsed recipient and amount with bank form values.

## Important safety limitation
This project only checks consistency between spoken intent and entered form values.
It does not verify the speaker's identity, detect voice deepfakes, authorize a transaction,
or send money. Names that Whisper misrecognises must be confirmed by the user.

## Setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

FFmpeg must be installed and available in PATH:

```powershell
ffmpeg -version
python -c "import shutil; print(shutil.which('ffmpeg'))"
```

Copy `.env.example` to `.env`, then put your own Bedrock API key in `.env`:
- `AWS_BEARER_TOKEN_BEDROCK`
- `AWS_DEFAULT_REGION`
- `BEDROCK_MODEL_ID`

Do not commit `.env` to GitHub. Do not paste API keys into source code or chat.
If a key has ever been exposed, revoke it and create a replacement.

## Run

```powershell
python main.py
```

API docs: http://127.0.0.1:8000/docs

## Endpoints

- `GET /health`: service health
- `POST /transcribe`: audio -> transcript
- `POST /analyze-text`: transcript + bank form -> Claude parse + verification
- `POST /process`: audio + bank form -> full pipeline

For `/process`, upload:
- `file`: audio file (`wav`, `mp3`, `m4a`, `flac`, `ogg`, `webm`)
- `bank_recipient`: recipient name shown in the bank form
- `bank_amount`: amount shown in the bank form
- `bank_currency`: e.g. `TWD`

## Example expected result

The `verification.overall_status` value is:
- `match`: parsed required fields match the bank form
- `mismatch`: at least one compared field differs
- `needs_confirmation`: missing/uncertain information or non-transfer intent

Even `match` is not transaction authorisation.
