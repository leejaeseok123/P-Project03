import asyncio
import json
import struct
import threading
import unittest

from fastapi.testclient import TestClient

from llm.voice.app import create_app
from llm.voice.audio import Segmenter
from llm.voice.config import VoiceSettings
from llm.voice.server import VoiceError, VoiceService


def pcm(milliseconds, amplitude=4000):
    return struct.pack("<h", amplitude) * int(milliseconds * 16)


def start(session_id="test"):
    return {"type": "start", "session_id": session_id, "encoding": "pcm_s16le", "sample_rate": 16000, "channels": 1}


class FakeASR:
    def __init__(self):
        self.loaded = 0
        self.received = []

    def load(self):
        self.loaded += 1

    def transcribe(self, audio):
        self.received.append(audio)
        return f"전사 {len(audio)}"


class SegmentationTests(unittest.TestCase):
    def settings(self, **changes):
        return VoiceSettings(silence_ms=100, pre_roll_ms=40, max_utterance_ms=1000, **changes)

    def test_silence_is_not_transcribed(self):
        segmenter = Segmenter(self.settings())
        self.assertEqual(segmenter.feed(pcm(1000, 0)), [])
        self.assertEqual(segmenter.flush(), [])

    def test_silence_boundary_and_pre_roll(self):
        segmenter = Segmenter(self.settings())
        segments = segmenter.feed(pcm(100, 0) + pcm(100) + pcm(100, 0))
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].reason, "silence")
        self.assertEqual(segments[0].start_sample, 60 * 16)
        self.assertEqual(segments[0].end_sample, 300 * 16)
        self.assertEqual(len(segments[0].pcm), 240 * 32)
        self.assertEqual(segmenter.flush(), [])

    def test_partial_frame_is_flushed_once(self):
        segmenter = Segmenter(self.settings())
        audio = struct.pack("<h", 4000) * 37
        self.assertEqual(segmenter.feed(audio), [])
        self.assertEqual(segmenter.flush()[0].pcm, audio)
        self.assertEqual(segmenter.flush(), [])

    def test_packet_boundaries_do_not_change_segments(self):
        audio = pcm(100, 0) + pcm(180) + pcm(140, 0) + pcm(83)
        expected = Segmenter(self.settings())
        expected_result = expected.feed(audio) + expected.flush()
        actual = Segmenter(self.settings())
        results = []
        for offset in range(0, len(audio), 222):
            results.extend(actual.feed(audio[offset:offset + 222]))
        results.extend(actual.flush())
        self.assertEqual(results, expected_result)

    def test_long_speech_is_bounded_without_lost_samples(self):
        segmenter = Segmenter(VoiceSettings(max_utterance_ms=200, pre_roll_ms=0))
        audio = pcm(1023)
        segments = segmenter.feed(audio) + segmenter.flush()
        self.assertEqual(b"".join(segment.pcm for segment in segments), audio)
        self.assertTrue(all(len(segment.pcm) <= 200 * 32 for segment in segments))

    def test_odd_pcm_is_rejected(self):
        with self.assertRaises(ValueError):
            Segmenter(self.settings()).feed(b"x")


class VoiceAPITests(unittest.TestCase):
    def setUp(self):
        self.asr = FakeASR()
        self.service = VoiceService(self.asr, VoiceSettings(silence_ms=100, pre_roll_ms=0))
        self.client = TestClient(create_app(self.service))
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)

    def test_health_does_not_load_asr(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok", "asr_loaded": False})
        self.assertEqual(self.asr.loaded, 0)

    def test_stop_flushes_final_audio_and_returns_metrics(self):
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_json(start())
            self.assertEqual(ws.receive_json()["mode"], "utterance_final")
            audio = pcm(83)
            ws.send_bytes(audio)
            ws.send_json({"type": "stop"})
            result = ws.receive_json()
            self.assertEqual((result["type"], result["session_id"], result["utterance_id"]), ("transcript", "test", 1))
            self.assertTrue(result["is_final"])
            self.assertEqual(result["end_reason"], "stop")
            self.assertGreaterEqual(result["metrics"]["inference_ms"], 0)
            self.assertEqual(result["metrics"]["audio_ms"], 83)
            finished = ws.receive_json()
            self.assertEqual((finished["type"], finished["transcripts"]), ("finished", 1))
        self.assertEqual(self.asr.received, [audio])

    def test_silence_only_finishes_with_no_prediction(self):
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_json(start())
            ws.receive_json()
            ws.send_bytes(pcm(200, 0))
            ws.send_json({"type": "stop"})
            result = ws.receive_json()
            self.assertEqual((result["type"], result["transcripts"]), ("finished", 0))
        self.assertEqual(self.asr.received, [])

    def test_invalid_start_and_audio(self):
        for first in ({"type": "stop"}, {**start(), "sample_rate": 44100}, {**start(), "encoding": "m4a"}):
            with self.subTest(first=first), self.client.websocket_connect("/internal/voice/stream") as ws:
                ws.send_json(first)
                self.assertEqual(ws.receive_json()["code"], "invalid_start")
        for payload in (b"", b"x", b"\0" * 64002):
            with self.subTest(size=len(payload)), self.client.websocket_connect("/internal/voice/stream") as ws:
                ws.send_json(start())
                ws.receive_json()
                ws.send_bytes(payload)
                self.assertEqual(ws.receive_json()["code"], "invalid_audio")

    def test_start_is_required_before_binary_audio(self):
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_bytes(pcm(20))
            self.assertEqual(ws.receive_json()["code"], "invalid_control")

    def test_duplicate_start_is_rejected(self):
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_json(start())
            ws.receive_json()
            ws.send_json(start())
            self.assertEqual(ws.receive_json()["code"], "invalid_control")

    def test_sessions_are_isolated_and_model_is_loaded_once(self):
        with self.client.websocket_connect("/internal/voice/stream") as first:
            first.send_json(start("first"))
            first.receive_json()
            first.send_bytes(pcm(40))
            with self.client.websocket_connect("/internal/voice/stream") as second:
                second.send_json(start("second"))
                second.receive_json()
                second.send_bytes(pcm(60, 8000))
                second.send_json({"type": "stop"})
                self.assertEqual(second.receive_json()["text"], f"전사 {len(pcm(60))}")
                self.assertEqual(second.receive_json()["type"], "finished")
            first.send_json({"type": "stop"})
            self.assertEqual(first.receive_json()["text"], f"전사 {len(pcm(40))}")
            self.assertEqual(first.receive_json()["type"], "finished")
        self.assertEqual(self.asr.loaded, 1)
        self.assertCountEqual(self.asr.received, [pcm(40), pcm(60, 8000)])

    def test_duplicate_session_id_does_not_release_original(self):
        with self.client.websocket_connect("/internal/voice/stream") as first:
            first.send_json(start())
            first.receive_json()
            with self.client.websocket_connect("/internal/voice/stream") as second:
                second.send_json(start())
                self.assertEqual(second.receive_json()["code"], "session_in_use")
            self.assertIn("test", self.service.sessions)
            first.send_json({"type": "stop"})
            self.assertEqual(first.receive_json()["type"], "finished")

    def test_disconnect_cleans_up_and_id_can_be_reused(self):
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_json(start())
            ws.receive_json()
            ws.send_bytes(pcm(40))
        # TestClient waits for endpoint cancellation/cleanup on context exit.
        with self.client.websocket_connect("/internal/voice/stream") as ws:
            ws.send_json(start())
            self.assertEqual(ws.receive_json()["type"], "ready")
            ws.send_json({"type": "stop"})
            self.assertEqual(ws.receive_json()["type"], "finished")
        self.assertEqual(self.asr.received, [])

    def test_backpressure_rejects_excess_utterances(self):
        service = VoiceService(FakeASR(), VoiceSettings(max_utterance_ms=100, pre_roll_ms=0, queue_size=1))
        with TestClient(create_app(service)) as client:
            with client.websocket_connect("/internal/voice/stream") as ws:
                ws.send_json(start())
                ws.receive_json()
                # One packet completes several segments before the worker can drain.
                ws.send_bytes(pcm(400))
                self.assertEqual(ws.receive_json()["code"], "backpressure")

    def test_model_failure_is_reported_without_internal_details(self):
        def fail():
            raise RuntimeError("private model cache path")
        self.asr.load = fail
        with self.assertLogs("llm.voice.server", level="ERROR"):
            with self.client.websocket_connect("/internal/voice/stream") as ws:
                ws.send_json(start())
                error = ws.receive_json()
                self.assertEqual(error["code"], "asr_unavailable")
                self.assertNotIn("private", json.dumps(error))


class InferenceCancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_await_keeps_gpu_lock_until_thread_finishes(self):
        entered = threading.Event()
        release = threading.Event()
        asr = FakeASR()

        def blocking(audio):
            entered.set()
            release.wait(2)
            return "done"

        asr.transcribe = blocking
        service = VoiceService(asr)
        task = asyncio.create_task(service.transcribe(pcm(20)))
        try:
            for _ in range(200):
                if entered.is_set():
                    break
                await asyncio.sleep(0.005)
            self.assertTrue(entered.is_set())
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertTrue(service._inference_lock.locked())
        finally:
            release.set()
        for _ in range(200):
            if not service._inference_lock.locked():
                break
            await asyncio.sleep(0.005)
        self.assertFalse(service._inference_lock.locked())


if __name__ == "__main__":
    unittest.main()
