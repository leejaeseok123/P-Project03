import asyncio
import io
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import UploadFile
from starlette.requests import Request
from backend.api_server.api import voice_chunk as voice


class Socket:
    def __init__(self):
        self.incoming = asyncio.Queue()
        self.sent = asyncio.Queue()

    def __aiter__(self):
        return self

    async def __anext__(self):
        event = await self.incoming.get()
        if event is None:
            raise StopAsyncIteration
        return json.dumps(event)

    async def send(self, data):
        await self.sent.put(data)

    async def close(self):
        await self.incoming.put(None)


class RiskClient:
    def __init__(self):
        self.allow = asyncio.Event()
        self.posts = []

    async def post(self, url, *, json):
        self.posts.append(json)
        await self.allow.wait()
        result = {"utterance_id": json["utterance_id"], "score": .1,
                  "alert_stage": "none", "alert_level": 0, "alert_label": "무경보",
                  "model_version": "test", "analysis_status": "completed", "risk_level": "unknown"}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: result)


def transcript(number=1):
    return {"type": "transcript", "utterance_id": number, "text": f"테스트 {number}",
            "end_reason": "silence", "metrics": {"inference_ms": 20}}


def test_transcript_arrives_before_slow_risk_and_risk_is_delivered_later():
    async def scenario():
        ws, client = Socket(), RiskClient()
        relay = voice.Relay(ws=ws, risk_url="http://risk", risk_client=client)
        reader = asyncio.create_task(voice.read_loop(relay))
        try:
            waiter = asyncio.create_task(voice.wait_for_result(relay, timeout=5))
            await ws.incoming.put(transcript())
            await asyncio.wait_for(waiter, 2)
            response = voice.take_result(relay)
            assert response["text"] == "테스트 1"
            assert response["analysis_status"] == "pending"
            assert response["utterances"][0]["metrics"]["inference_ms"] == 20
            client.allow.set()
            await asyncio.wait_for(relay.updated.wait(), 2)
            response = voice.take_result(relay)
            assert response["text"] is None  # not duplicated
            assert response["risk_utterance_id"] == 1
            assert response["alert_stage"] == "none"
            assert response["analysis"]["revision"] == 1
            assert response["analysis"]["transcript"] == "테스트 1"
        finally:
            await ws.close()
            await asyncio.wait_for(reader, 2)
    asyncio.run(scenario())


def test_same_client_is_reused_across_utterances():
    async def scenario():
        ws, client = Socket(), RiskClient()
        client.allow.set()
        relay = voice.Relay(ws=ws, risk_url="http://risk", risk_client=client)
        for event in (transcript(1), transcript(2), {"type": "finished"}):
            await ws.incoming.put(event)
        await voice.read_loop(relay)
        result = voice.take_result(relay)
        assert len(client.posts) == 2
        assert [event["utterance_id"] for event in result["utterances"]] == [1, 2]
        assert result["risk_utterance_id"] == 2
    asyncio.run(scenario())


def test_waiting_response_does_not_hold_audio_upload_lock():
    async def scenario():
        ws = Socket()
        relay = voice.Relay(ws=ws)
        settings = SimpleNamespace(mock_mode=None, ai_server_url="http://localhost:8001", max_upload_bytes=1024)
        request = Request({"type": "http", "app": SimpleNamespace(state=SimpleNamespace(settings=settings))})
        async def upload(index):
            return await voice.receive_chunk(request, "test-latency", index, False,
                                             UploadFile(io.BytesIO(bytes([index, 0])), filename="test.wav"))
        with patch.object(voice, "get_relay", AsyncMock(return_value=relay)), patch.object(voice, "to_pcm", lambda x: x):
            first = asyncio.create_task(upload(0))
            assert await asyncio.wait_for(ws.sent.get(), 2) == b"\x00\x00"
            second = asyncio.create_task(upload(1))
            assert await asyncio.wait_for(ws.sent.get(), 2) == b"\x01\x00"
            assert not first.done()  # still waiting for ASR, second upload already sent
            relay.texts.append("빠른 전사")
            relay.text_events.append({"utterance_id": 1, "text": "빠른 전사", "end_reason": "silence",
                                      "metrics": {}, "received_at": time.monotonic()})
            relay.updated.set()
            responses = await asyncio.gather(first, second)
            assert sum(bool(r["text"]) for r in responses) == 1
            assert relay.next_index == 2
    asyncio.run(scenario())


def test_silent_wait_is_bounded_and_finished_sessions_do_not_wait():
    async def scenario():
        relay = voice.Relay(ws=Socket())
        await asyncio.wait_for(voice.wait_for_result(relay, timeout=.01), 2)
        relay.finished.set()
        await asyncio.wait_for(voice.wait_for_result(relay, timeout=100), 2)
    asyncio.run(scenario())
