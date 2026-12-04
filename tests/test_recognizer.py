from pathlib import Path

import pytest

from speech import SpeechRecognizer


class FakeWhisperModel:
    def transcribe(self, audio_path: str, **kwargs: object) -> dict[str, str]:
        return {"text": " 我要匯款三萬元給王小明 "}


class EmptyWhisperModel:
    def transcribe(self, audio_path: str, **kwargs: object) -> dict[str, str]:
        return {"text": "   "}


def make_audio_file(tmp_path: Path, name: str = "sample.wav") -> Path:
    audio_file = tmp_path / name
    audio_file.write_bytes(b"fake audio bytes")
    return audio_file


def test_transcribe_returns_trimmed_text(tmp_path: Path) -> None:
    audio_file = make_audio_file(tmp_path)
    recognizer = SpeechRecognizer()
    recognizer._model = FakeWhisperModel()

    result = recognizer.transcribe(audio_file)

    assert result == {
        "transcript": "我要匯款三萬元給王小明",
        "language": "zh",
        "status": "success",
    }


def test_missing_audio_file_raises(tmp_path: Path) -> None:
    recognizer = SpeechRecognizer()

    with pytest.raises(FileNotFoundError):
        recognizer.transcribe(tmp_path / "missing.wav")


def test_empty_audio_file_raises(tmp_path: Path) -> None:
    audio_file = tmp_path / "empty.wav"
    audio_file.write_bytes(b"")
    recognizer = SpeechRecognizer()

    with pytest.raises(ValueError, match="empty"):
        recognizer.transcribe(audio_file)


def test_unsupported_extension_raises(tmp_path: Path) -> None:
    audio_file = make_audio_file(tmp_path, "sample.txt")
    recognizer = SpeechRecognizer()

    with pytest.raises(ValueError, match="Unsupported audio format"):
        recognizer.transcribe(audio_file)


def test_empty_transcript_has_empty_status(tmp_path: Path) -> None:
    audio_file = make_audio_file(tmp_path)
    recognizer = SpeechRecognizer()
    recognizer._model = EmptyWhisperModel()

    result = recognizer.transcribe(audio_file)

    assert result["transcript"] == ""
    assert result["status"] == "empty_transcript"
