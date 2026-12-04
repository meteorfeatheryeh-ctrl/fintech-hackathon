# Voice Transaction Verification API

Pipeline:
1. Upload audio.
2. Local Whisper converts speech to text.
3. Claude on Amazon Bedrock extracts transfer intent as JSON.
4. The verifier compares the parsed recipient, amount, currency, purpose and transaction type with bank form values.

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
- `AWS_DEFAULT_REGION` (`us-east-1` or `us-west-2`)
- `BEDROCK_MODEL_ID` (a Converse-enabled model or inference profile available to your account)
- `BEDROCK_REQUESTS_PER_MINUTE` (set to the competition allowance for this service)

The request limit is per process. Run one worker for the demo. A missing or zero limit disables Bedrock calls. Automatic retries are disabled.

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
- `bank_purpose`: e.g. `舞台道具租金`
- `bank_transaction_type`: `transfer` for a funds transfer

Use Swagger UI at `/docs` to try `POST /process` with locally synthesized audio saying “我要轉新台幣三千元給星球道具社，付舞台道具租金。” Enter `星球道具社`, `3000`, `TWD`, `舞台道具租金` and `transfer` in the corresponding fields. Try `30000` for a mismatch. Only the transcript is sent to Bedrock. Use fictional fixtures for all demos.

## Example expected result

The `verification.overall_status` value is:
- `match`: parsed required fields match the bank form
- `mismatch`: at least one compared field differs
- `needs_confirmation`: missing/uncertain information or non-transfer intent

`verification.intent_anomaly` is `false` for a match, `true` for a mismatch and `null` when confirmation is required. `transaction_authorized` is always `false`. A rate limit returns HTTP 429 and an upstream parsing failure returns HTTP 502.

## Integrate the API

From this directory, use Python 3.12 and an independent environment. For example,
on macOS or Linux run:

```sh
python3.12 -m venv /tmp/fintech-bedrock-venv
source /tmp/fintech-bedrock-venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

FastAPI serves Swagger UI at `http://127.0.0.1:8000/docs` and the machine-readable
contract at `/openapi.json`. The environment can use the repository root's ignored
`.env`; a closer `.env` in this directory takes precedence when dotenv discovers it.
Use `AWS_BEARER_TOKEN_BEDROCK` for the Bedrock key or use the SDK's IAM credentials.
The verified Nova Lite configuration uses `AWS_DEFAULT_REGION=us-east-1`,
`BEDROCK_MODEL_ID=amazon.nova-lite-v1:0`, and
`BEDROCK_REQUESTS_PER_MINUTE=1`. Coordinate an exclusive test window with the team
and allow at least 65 seconds between real inference requests, including across
server restarts. The process-local limiter cannot coordinate independent clients.

`CORS_ORIGINS` is a comma-separated list of frontend origins. `WHISPER_MODEL`
defaults to `base`, `WHISPER_LANGUAGE` to `zh`, and `MAX_AUDIO_MB` to `20`.
Whisper requires an `ffmpeg` executable on `PATH`; an independent binary works.
The first audio request may download Whisper model weights into its local cache.

### Request and response

Send JSON to `POST /analyze-text`:

```json
{
  "transcript": "我要轉新台幣兩百元給星球道具社，與朋友聚餐。",
  "bank_recipient": "星球道具社",
  "bank_amount": "200",
  "bank_currency": "TWD",
  "bank_purpose": "吃飯",
  "bank_transaction_type": "transfer"
}
```

For `POST /process`, send the same `bank_*` fields as multipart text fields
and supply synthetic audio in `file` instead of `transcript`. The response
contains `transcript`, `transaction_intent`, `bank_form`, and `verification`.
The audio endpoint adds `language` and `speech_status`.

The model returns the raw spoken `purpose`, `purpose_category` and
`purpose_detail` in the same Converse request. The categories are `food`,
`transport`, `shopping`, `rent`, `medical`, `education`, `entertainment`,
`other` and `unknown`. The form maps to the same taxonomy through the
explicit aliases in `transaction/purpose.py`. For example, “吃飯” and
“與朋友聚餐” map to `food/dining`, while “外送餐費” maps to
`food/meal_delivery`. A shared category alone is insufficient. An unmapped or
uncertain detail requires confirmation. Monetary values, currencies and
recipients keep their field-specific comparisons.

Read each field status from `verification.comparisons`. The purpose row includes
`spoken_category`, `spoken_detail`, `bank_form_category` and
`bank_form_detail`. `verification.mismatched_fields` identifies explicit
differences, and `verification.fields_needing_confirmation` identifies
incomplete or ambiguous fields. A match reports consistency only. Fraud risk
is assessed separately, and `transaction_authorized` stays false.

Run the local regression suite with `python -m pytest -q` in this directory.
The API regression tests replace the Bedrock client and make zero AWS calls.
