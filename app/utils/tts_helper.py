"""
Script helper para edge-tts com word boundaries.
Roda em subprocess separado para evitar conflito com o event loop do uvicorn.
Uso: python tts_helper.py <texto> <voz> <audio_path> <timings_path>
"""
import asyncio
import json
import sys
from pathlib import Path

import edge_tts


async def main(text: str, voice: str, audio_path: str, timings_path: str) -> None:
    communicate = edge_tts.Communicate(text, voice)

    audio_data = b""
    word_timings = []

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            word_timings.append({
                "word":  chunk["text"],
                "start": chunk["offset"] / 10_000_000,        # 100ns → segundos
                "end":   (chunk["offset"] + chunk["duration"]) / 10_000_000,
            })

    Path(audio_path).write_bytes(audio_data)
    Path(timings_path).write_text(
        json.dumps(word_timings, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    if len(sys.argv) != 5:
        print("Uso: python tts_helper.py <texto> <voz> <audio> <timings>")
        sys.exit(1)

    _, text, voice, audio_path, timings_path = sys.argv
    asyncio.run(main(text, voice, audio_path, timings_path))
