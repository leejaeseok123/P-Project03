import argparse
import asyncio
import contextlib
import io
import json
import socket
import struct
import sys
import tempfile
import threading
import time
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import uvicorn

from llm.voice.app import create_app
from llm.voice.client import microphone, replay, run, validate_wav
from llm.voice.config import VoiceSettings
from llm.voice.server import VoiceService


def write_wav(path, audio, rate=16000):
    with wave.open(str(path), "wb") as recording:
        recording.setnchannels(1)
        recording.setsampwidth(2)
        recording.setframerate(rate)
        recording.writeframes(audio)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_replay_is_paced_and_preserves_last_short_packet(self):
        audio = struct.pack("<h", 4000) * 4000  # 250 ms = 200 + 50 ms.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scenario.wav"
            write_wav(path, audio)
            started = time.perf_counter()
            chunks = [chunk async for chunk in replay(path, asyncio.Event())]
        self.assertEqual(list(map(len, chunks)), [6400, 1600])
        self.assertEqual(b"".join(chunks), audio)
        self.assertGreaterEqual(time.perf_counter() - started, 0.24)

    async def test_incompatible_wav_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong.wav"
            write_wav(path, b"\0\0" * 100, rate=44100)
            with wave.open(str(path), "rb") as recording:
                with self.assertRaises(ValueError):
                    validate_wav(recording)

    async def test_capture_uses_fake_device_and_drains_queued_audio_on_stop(self):
        stopped = asyncio.Event()
        payload = struct.pack("<h", 4000) * 3200

        class FakeStream:
            def __init__(self, **kwargs):
                self.callback = kwargs["callback"]

            def __enter__(self):
                self.callback(payload, 3200, None, False)
                self.callback(payload, 3200, None, False)
                asyncio.get_running_loop().call_soon(stopped.set)
                return self

            def __exit__(self, *args):
                pass

        with patch.dict(sys.modules, {"sounddevice": types.SimpleNamespace(RawInputStream=FakeStream)}):
            chunks = [chunk async for chunk in microphone(None, 1, stopped)]
        self.assertEqual(chunks, [payload, payload])

    async def test_real_websocket_replay_client_receives_transcript_and_finished(self):
        class FakeASR:
            def load(self):
                pass

            def transcribe(self, audio):
                return "테스트 전사문"

        service = VoiceService(FakeASR(), VoiceSettings(pre_roll_ms=0))
        server = uvicorn.Server(uvicorn.Config(create_app(service), log_level="error", lifespan="off"))
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(500):
                if server.started:
                    break
                if not thread.is_alive():
                    self.fail("Test WebSocket server stopped before startup")
                await asyncio.sleep(0.01)
            self.assertTrue(server.started)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "scenario.wav"
                write_wav(path, struct.pack("<h", 4000) * 4800)
                args = argparse.Namespace(url=f"ws://127.0.0.1:{port}/internal/voice/stream",
                                          session_id="network-test", wav=str(path), device=None,
                                          seconds=1, ready_timeout=5, drain_timeout=5)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    await run(args)
            events = [json.loads(line) for line in output.getvalue().splitlines() if line.startswith("{")]
            self.assertEqual([event["type"] for event in events], ["ready", "transcript", "finished"])
            self.assertEqual(events[1]["text"], "테스트 전사문")
            self.assertEqual(events[-1]["audio_bytes"], 9600)
            self.assertEqual(events[-1]["transcripts"], 1)
        finally:
            server.should_exit = True
            await asyncio.to_thread(thread.join, 5)
            sock.close()
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
