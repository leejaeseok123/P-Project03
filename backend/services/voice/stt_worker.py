"""Isolated faster-whisper runner; stdout contains only the JSON response."""
import argparse
import json
import os
from pathlib import Path


def main():
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    device = os.getenv("VOICE_STT_DEVICE", "cpu")
    name = os.getenv("VOICE_STT_MODEL", "small")
    model = WhisperModel(name, device=device,
                         compute_type=os.getenv("VOICE_STT_COMPUTE_TYPE", "int8" if device == "cpu" else "float16"),
                         cpu_threads=int(os.getenv("VOICE_STT_THREADS", "4")))
    segments, info = model.transcribe(str(args.path), language="ko", beam_size=5,
                                      vad_filter=True, condition_on_previous_text=False)
    rows = [{"text": s.text.strip(), "start": float(s.start), "end": float(s.end)}
            for s in segments if s.text.strip()]
    print(json.dumps({"segments": rows, "language": info.language,
                      "duration_seconds": float(info.duration), "model": name,
                      "engine": "faster-whisper"}, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
