# URL and SMS AI Integration

Voice uses a local replaceable function and does not require `AI_SERVER_URL`.
See [Voice integration](VOICE_INTEGRATION.md) for its real local STT/A.X implementation and database flow.

The backend accepts requests, calls the AI server, and stores results for the existing result/history endpoints.
Frontend requests and HTTP 202 responses keep the same format.

```text
Frontend -> POST /api/url or /api/sms -> HTTP 202 with request UUID
Backend background task -> POST /internal/url or /internal/sms on AI server
Backend -> save result/error in database
Frontend -> GET /api/result/{id} until completed or failed
```

## Environment

Settings are read from `backend/api_server/.env` or process environment variables.
For a new setup, copy `.env.example` to `.env`. Edit an existing `.env` instead of replacing it.

```dotenv
AI_SERVER_URL=http://127.0.0.1:8001
AI_TIMEOUT_SECONDS=30
```

- `AI_SERVER_URL`: Base URL only, without `/internal/url` or `/internal/sms`.
- `AI_TIMEOUT_SECONDS`: Positive HTTP timeout in seconds.
- `CORS_ORIGINS`: Optional JSON list of browser origins. For local Expo web testing, use `["http://localhost:8081","http://127.0.0.1:8081"]` and restart the backend. The default is an empty list; native Android requests do not require CORS.
- No AI URL: regular-mode URL/SMS requests stay `pending`, matching the original behavior.
- `--mock true` or `--mock false`: fixed demo responses; no AI requests or database writes.
- Voice: saved upload → local `analyze_voice()` → validated result saved to the database. No AI HTTP request is made.

The loopback example assumes the backend runs directly on the same laptop as the SSH tunnel.
If the backend runs on another machine or in a container, `127.0.0.1` refers to that machine/container.
Changing this variable does not grant network or SSH access to a private GPU server.

## Standalone Backend Setup

The backend can run without installing the root project's GPU/STT dependencies.
For example, create a separate Python 3.12 environment. Run these commands from the project root in PowerShell:

```powershell
uv venv --python 3.12 "$env:USERPROFILE\venvs\p-project-backend"
uv pip install --python "$env:USERPROFILE\venvs\p-project-backend\Scripts\python.exe" -r backend/api_server/requirements.txt
```

With `.env` configured and the SSH tunnel open, start regular mode:

```powershell
& "$env:USERPROFILE\venvs\p-project-backend\Scripts\python.exe" backend/api_server/main.py --port 8000
```

Do not pass `--mock` when testing actual AI analysis. The backend listens on port 8000; the AI tunnel uses port 8001.
The GPU AI server must also be running. Backend `/health` checks only the backend process, not AI connectivity.

## URL Request and Result

In another PowerShell window:

```powershell
$accepted = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/url" -Method Post -ContentType "application/json" -Body '{"url":"https://example.com"}'
$accepted
```

The backend creates the UUID and sends `{"id":"<UUID>","url":"https://example.com/"}` to the AI server.
The frontend does not send the ID when submitting a new request.

Query the result, repeating as needed until `status` is `completed` or `failed`:

```powershell
$result = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/api/result/$($accepted.id)"
[System.Text.Encoding]::UTF8.GetString($result.RawContentStream.ToArray()) | ConvertFrom-Json | ConvertTo-Json -Depth 10
```

This reads Korean response text as UTF-8 in Windows PowerShell 5.1.
For SMS, POST `{"text":"..."}` to `/api/sms`, encoding Korean request text as UTF-8 bytes.
Use the same result endpoint with the returned ID.

## Separate URL/SMS and transcription processes

URL/SMS and GPU transcription can use different Python environments. When the
URL/SMS API listens on port 8003 and transcription on port 8001, set both addresses
in the backend process environment:

```powershell
$env:AI_SERVER_URL = "http://127.0.0.1:8003"
$env:VOICE_WS_URL = "ws://127.0.0.1:8001/internal/voice/stream"
python -m backend.api_server.main
```

Forward both loopback ports through SSH when the AI services run remotely.
`VOICE_WS_URL` is read from the process environment, not the backend `.env` file.
The SMS v2 artifact requires `scikit-learn==1.9.0` in the URL/SMS environment;
the dedicated transcription environment can retain its existing dependencies.

The live backend requires `websockets>=15` and explicitly disables automatic
proxy discovery for the SSH-forwarded voice connection. A single reusable risk
HTTP client is prepared off the event loop during startup and closed at shutdown.
Chunk responses may wait up to 1.2 seconds for new transcript/risk notifications;
this wait releases the audio upload lock, so the following chunks keep flowing.
Transcripts can be returned before their risk classification finishes. Optional
utterance metrics report ASR inference/queue time, end reason and relay wait time.
Microphone latency must still be measured separately from synthetic audio replay.

## Result Handling

- AI responses must contain `id`, `risk_level`, `score`, `summary`, `reasons`, and `details`.
- The response ID must match the request ID. Scores must be in 0–1 or `null`.
- Valid results are stored with `completed`; backend-owned IDs, timestamps, and status are preserved.
- Timeouts, connection errors, non-success HTTP responses, malformed JSON, and invalid results produce `failed`.
- Public errors use fixed messages and do not include private server URLs or response bodies.
- `recommendation` is optional; it is saved when returned and defaults to `null` otherwise.
- Both completed and failed analyses appear in `/api/history`.

Background tasks run in the backend process, with no automatic retries or durable job queue.
If the process stops during analysis, a request can remain `pending` or `processing`; this version does not recover interrupted jobs.
The configured HTTP timeout applies to HTTP operations, not an absolute end-to-end job deadline.

## Tests

```powershell
uv pip install --python "$env:USERPROFILE\venvs\p-project-backend\Scripts\python.exe" pytest
& "$env:USERPROFILE\venvs\p-project-backend\Scripts\python.exe" -m pytest backend/test -q
```

Tests use simulated AI HTTP responses and temporary SQLite databases; no research GPU access is required.
They cover successful URL/SMS analysis, persisted results, AI failures, response validation, configuration, mock mode, and input validation.
