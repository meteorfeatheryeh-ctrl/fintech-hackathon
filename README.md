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
