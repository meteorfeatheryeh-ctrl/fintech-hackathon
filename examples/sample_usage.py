"""Example: transcribe a local audio file from the command line."""

import argparse

from speech import SpeechRecognizer


def main() -> None:
    parser = argparse.ArgumentParser(description="Transcribe an audio file with Whisper.")
    parser.add_argument("audio_path", help="Path to an audio file, e.g. recording.wav")
    parser.add_argument(
        "--model",
        default="base",
        choices=["tiny", "base", "small", "medium", "large"],
        help="Whisper model size (default: base).",
    )
    args = parser.parse_args()

    recognizer = SpeechRecognizer(model_name=args.model, language="zh")
    result = recognizer.transcribe(args.audio_path)

    print("辨識狀態：", result["status"])
    print("辨識文字：", result["transcript"])
    print("語言：", result["language"])


if __name__ == "__main__":
    main()
