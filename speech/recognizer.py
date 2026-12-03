"""Local speech-to-text recognition powered by OpenAI Whisper."""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any


SUPPORTED_MODELS = {"tiny", "base", "small", "medium", "large"}
SUPPORTED_AUDIO_EXTENSIONS = {
    ".wav",
    ".mp3",
    ".m4a",
    ".flac",
    ".ogg",
    ".webm",
}


class SpeechRecognizer:
    """Transcribe audio files into text using a locally running Whisper model.

    The model is loaded lazily on the first call to :meth:`transcribe` and then
    reused by this instance. For Chinese speech, the default language is ``zh``.
    """

    def __init__(self, model_name: str = "base", language: str = "zh") -> None:
        if model_name not in SUPPORTED_MODELS:
            allowed = ", ".join(sorted(SUPPORTED_MODELS))
            raise ValueError(f"Unsupported model '{model_name}'. Choose one of: {allowed}.")

        if not isinstance(language, str) or not language.strip():
            raise ValueError("language must be a non-empty string.")

        self.model_name = model_name
        self.language = language.strip()
        self._model: Any | None = None
        self._model_lock = Lock()

    def _load_model(self) -> Any:
        """Load Whisper once, on demand."""
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    try:
                        import whisper
                    except ImportError as exc:
                        raise RuntimeError(
                            "Whisper is not installed. Run: "
                            "python -m pip install -r requirements.txt"
                        ) from exc

                    self._model = whisper.load_model(self.model_name)

        return self._model

    def transcribe(self, audio_path: str | Path) -> dict[str, str]:
        """Transcribe an audio file and return a stable result dictionary.

        Args:
            audio_path: Path to a supported audio file.

        Returns:
            A dictionary containing ``transcript``, ``language`` and ``status``.

        Raises:
            FileNotFoundError: If the path does not exist.
            ValueError: If the path is not a supported, non-empty audio file.
            RuntimeError: If Whisper cannot be imported.
        """
        path = Path(audio_path).expanduser()

        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")
        if not path.is_file():
            raise ValueError("audio_path must point to a file.")
        if path.suffix.lower() not in SUPPORTED_AUDIO_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_AUDIO_EXTENSIONS))
            raise ValueError(f"Unsupported audio format. Supported extensions: {allowed}.")
        if path.stat().st_size == 0:
            raise ValueError("Audio file is empty.")

        model = self._load_model()
        raw_result = model.transcribe(
            str(path),
            language=self.language,
            task="transcribe",
            fp16=False,
        )

        transcript = str(raw_result.get("text", "")).strip()

        return {
            "transcript": transcript,
            "language": self.language,
            "status": "success" if transcript else "empty_transcript",
        }
