from pathlib import Path
import whisper


class SpeechRecognizer:
    """Local speech-to-text wrapper using OpenAI Whisper."""

    SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"}

    def __init__(self, model_name: str = "base", language: str = "zh"):
        self.model_name = model_name
        self.language = language
        self._model = None

    def _load_model(self):
        if self._model is None:
            self._model = whisper.load_model(self.model_name)
        return self._model

    def transcribe(self, audio_path: str | Path) -> dict:
        path = Path(audio_path)
        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")
        if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported audio format: {path.suffix}")

        model = self._load_model()
        result = model.transcribe(
            str(path),
            language=self.language,
            task="transcribe",
            fp16=False,
        )
        return {
            "transcript": (result.get("text") or "").strip(),
            "language": result.get("language", self.language),
            "status": "success",
        }
