"""Live chunk transport with finalized ASR events and session-scoped classification."""
import asyncio
import io
import json
import wave
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.api_server.api import voice_chunk
from backend.api_server.config import Settings
from backend.api_server.main import create_app
from backend.services.voice import analyzer


class Call:
    def __init__(self):
        self.step = 0

    def push(self, text):
        self.step += 1
        return dict(alert_level=1 if self.step == 1 else 2, max_score=.6,
                    learned_pooled_score=.7, alert_stage='caution' if self.step == 1 else 'emergency',
                    alert_label='주의' if self.step == 1 else '비상', model_version='unit-test',
                    first_attention_step=1, first_emergency_step=2 if self.step > 1 else None)


@pytest.fixture
def model(monkeypatch):
    cache = {}
    fake = SimpleNamespace(new_call=Call, baseline=SimpleNamespace(base_model=SimpleNamespace(
        encoder=SimpleNamespace(cache=cache))))
    monkeypatch.setattr(analyzer, 'get_model', lambda: fake)
    return fake


def test_live_call_accumulates_but_sessions_are_isolated(model):
    first, second = analyzer.LiveVoiceAnalysis(), analyzer.LiveVoiceAnalysis()
    one = first.push('안녕하세요.')
    two = first.push('돈을 보내세요.')
    isolated = second.push('다른 통화입니다.')
    assert (one['revision'], two['revision']) == (1, 2)
    assert two['transcript'] == '안녕하세요. 돈을 보내세요.'
    assert two['sentence_count'] == 2 and two['alert_stage'] == 'emergency'
    assert isolated['sentence_count'] == 1 and isolated['alert_stage'] == 'caution'


class ASRSocket:
    def __init__(self, fail=False):
        self.events = asyncio.Queue()
        self.fail = fail
        self.closed = False
        self.packets = 0

    async def send(self, message):
        if isinstance(message, bytes):
            self.packets += 1
            await self.events.put(json.dumps({'type':'transcript', 'text':'안전 계좌로 돈을 보내세요.'}))
        elif json.loads(message)['type'] == 'start':
            await self.events.put('{"type":"ready"}')
        else:
            if self.fail:
                await self.events.put('{"type":"error","message":"ASR failed"}')
            else:
                # Final text emitted only when stop flushes the remaining audio.
                await self.events.put(json.dumps({'type':'transcript', 'text':'앱을 설치하고 인증번호를 알려 주세요.'}))
            await self.events.put('{"type":"finished"}')

    async def recv(self):
        return await self.events.get()

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.recv()

    async def close(self):
        self.closed = True


def wav():
    audio = io.BytesIO()
    with wave.open(audio, 'wb') as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(16000)
        out.writeframes(b'\0\0' * 1600)
    return audio.getvalue()


@pytest.mark.parametrize('fail', [False, True])
def test_chunk_api_flushes_final_analysis(tmp_path, monkeypatch, model, fail):
    import websockets
    ws = ASRSocket(fail)
    async def connect(*args, **kwargs):
        return ws
    monkeypatch.setattr(websockets, 'connect', connect)
    settings = Settings(_env_file=None, mock_mode=None, ai_server_url='http://localhost:8001',
                        database_url=f'sqlite:///{tmp_path / "test.db"}', upload_dir=tmp_path/'uploads')
    with TestClient(create_app(settings)) as client:
        result = client.post('/api/voice/chunk', data=dict(session_id='test-live', chunk_index=0, is_last='true'),
                             files={'file':('chunk.wav', wav(), 'audio/wav')})
    assert ws.closed and 'test-live' not in voice_chunk._relays
    if fail:
        assert result.status_code == 502
    else:
        assert result.status_code == 200
        data = result.json()
        assert data['finished'] is True
        assert data['analysis']['revision'] == 2
        assert data['analysis']['sentence_count'] == 2
        assert data['analysis']['alert_stage'] == 'emergency'
        assert '인증번호' in data['analysis']['transcript']


def test_analysis_updates_before_stop_and_flushes_on_finish(model):
    async def run():
        ws = ASRSocket()
        relay = voice_chunk.Relay(ws=ws)
        task = asyncio.create_task(voice_chunk.read_loop(relay))
        await ws.send(b'audio')
        async def wait_revision(revision):
            while relay.analysis is None or relay.analysis['revision'] < revision:
                await asyncio.sleep(.001)
        try:
            await asyncio.wait_for(wait_revision(1), 2)
            assert not relay.finished.is_set()
            assert relay.analysis['alert_stage'] == 'caution'
            await ws.send('{"type":"stop"}')
            await asyncio.wait_for(task, 2)
            assert relay.finished.is_set() and relay.error is None
            assert relay.analysis['revision'] == 2
            assert relay.analysis['alert_stage'] == 'emergency'
        finally:
            task.cancel()
    asyncio.run(run())


def test_classifier_failure_is_not_returned_as_safe(model, monkeypatch):
    def fail(*args):
        raise RuntimeError('classifier unavailable')
    monkeypatch.setattr(analyzer.LiveVoiceAnalysis, 'push', fail)
    async def run():
        ws = ASRSocket()
        relay = voice_chunk.Relay(ws=ws)
        await ws.send(b'audio')
        await voice_chunk.read_loop(relay)
        assert relay.error and relay.finished.is_set()
        assert relay.analysis is None
    asyncio.run(run())
