"""Real audio/STT/model/API/SQLite smoke test; no patched inference.

Run: .venv/bin/python -m backend.services.voice.smoke_test /path/to/audio.wav
Uses an isolated temporary database, not the server's analysis history.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time


def main():
    from fastapi.testclient import TestClient
    from backend.api_server.config import Settings
    from backend.api_server.database import Store
    from backend.api_server.main import create_app

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('audio', type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    mime = {'.wav':'audio/wav','.mp3':'audio/mpeg','.m4a':'audio/mp4'}[args.audio.suffix.lower()]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='voice-api-smoke-') as folder:
        root = Path(folder)
        settings = Settings(_env_file=None, mock_mode=None, ai_server_url=None,
                            database_url=f'sqlite:///{root / "analysis.db"}',upload_dir=root/'uploads')
        with TestClient(create_app(settings)) as client:
            with args.audio.open('rb') as audio:
                accepted = client.post('/api/voice',files={'file':(args.audio.name,audio,mime)})
            assert accepted.status_code == 202, accepted.text
            aid = accepted.json()['id']
            response = client.get(f'/api/result/{aid}')
            assert response.status_code == 200
            result = response.json()
            assert result['status'] == 'completed', result
            assert result['details']['mock'] is False
            assert result['details']['sentence_results']
            history = client.get('/api/history?type=voice&status=completed').json()
            assert history['total'] == 1 and history['items'][0]['id'] == aid
        store = Store(settings.database_url)
        try:
            assert store.get(aid)['details'] == result['details']
        finally:
            store.engine.dispose()
    payload = {'audio_sha256':hashlib.sha256(args.audio.read_bytes()).hexdigest(),
               'elapsed_seconds':round(time.monotonic()-start,2),
               'checks':['upload_202','real_stt','real_ax','sentence_scores','result_200','history','sqlite_reopen'],
               'result':result}
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in payload.items() if k!='result'},ensure_ascii=False))
    print(json.dumps({'risk_level':result['risk_level'],'stage':result['details']['alert_label'],
                      'sentences':len(result['details']['sentence_results']),
                      'transcript':result['details']['transcript']},ensure_ascii=False))


if __name__ == '__main__':
    main()
