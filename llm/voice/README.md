# Voice transcription prototype

This prototype connects a live laptop microphone directly to the GPU AI server
over WebSocket. It does not require the frontend or backend. It also mounts the
voice endpoint in the existing `llm.app` without changing URL/SMS routes.

```text
Laptop microphone client -> existing SSH tunnel -> GPU voice server
Laptop terminal          <- confirmed utterance transcripts
```

## What is implemented

- Live microphone capture and 200 ms binary PCM packets.
- Optional WAV replay at real-time cadence, explicitly labeled simulated input.
- Per-connection segmentation using an RMS energy gate with pre-roll, a silence
  timeout, and a maximum utterance length. This is a simple baseline, not a trained
  VAD or a grammatical sentence detector. Background noise may trigger speech;
  quiet speech may be missed. Tune and evaluate it on recorded Korean scenarios.
- One cached Qwen model per server process. Model import/loading is deferred until
  the first valid session; `ready` is sent only after loading succeeds.
- Bounded utterance queues and serialized GPU inference. Processing overload
  stops the session with an error rather than silently dropping speech.
- Final audio flush on `stop`, transcript IDs, timings, and explicit completion.

The current mode is **utterance-final transcription**, not token-by-token ASR.
It returns a result after silence (default 700 ms) or after a continuous speech
segment reaches the limit (default 15 seconds). Every `transcript` is final for
that segment; a long sentence may span multiple segments. Clients append them
in `utterance_id` order rather than replacing the entire conversation.

The ASR endpoint emits transcripts without assigning risk scores. The submitted
voice classifier can be connected through the integration described below.
This ASR implementation does not save audio/transcript files. Clients print
transcripts locally; avoid logging private conversations.

## GPU server setup

Use the existing Python 3.12/3.13 `qwen-asr` environment and its working CUDA
PyTorch / Transformers installation. The standalone app does not load URL/SMS
models. Run from the repository root on `feature/voice-api`:

```bash
source ~/venvs/qwen-asr/bin/activate
uv pip install -r llm/voice/requirements-server.txt
python -m uvicorn llm.voice.app:app --host 127.0.0.1 --port 8001 \
  --workers 1 --ws-max-size 65536 --ws-max-queue 4
```

Stop another process using port 8001 first, or choose a different port and update
the tunnel/client. Do not use multiple workers: each loads a separate model and
has its own session registry and GPU lock. Do not use `--reload` for measurements.

The adapter reuses the FSS script's model and revision:

```text
Qwen/Qwen3-ASR-1.7B-hf
bcd2b5b7f32b480ab5790554cfa8347f246a14f3
```

It uses Transformers `AutoProcessor` / `AutoModelForMultimodalLM` in CUDA FP16.
It does not use or download the forced aligner. It loads local cached files only.
If necessary, explicitly download the model during setup:

```bash
hf download Qwen/Qwen3-ASR-1.7B-hf \
  --revision bcd2b5b7f32b480ab5790554cfa8347f246a14f3
```

An existing local model directory can be supplied with `VOICE_MODEL_PATH`.
To run all three AI functions, install these server extras in an environment
that also satisfies URL/SMS dependencies and start `llm.app:app` instead.
Keep the existing SMS scikit-learn version; do not run a blanket package upgrade.

The SSH forwarding command depends on your network. A placeholder example is:

```powershell
ssh -N -o ExitOnForwardFailure=yes -J <pc-user>@<pc-host> -L 127.0.0.1:8001:127.0.0.1:8001 <gpu-user>@<gpu-host>
```

`GET /health` on the standalone app checks HTTP liveness and reports
`asr_loaded`. HTTP liveness alone does not verify GPU inference or audio input.
The service is intended for localhost/SSH development. It has no application
authentication; keep it behind the existing tunnel until authenticated backend
integration is designed. A session ID is an identifier, not a credential.

## Laptop client

Create a small client-only environment on Windows (no PyTorch or GPU needed):

```powershell
py -3.12 -m venv "$env:USERPROFILE\venvs\p-project-voice-client"
& "$env:USERPROFILE\venvs\p-project-voice-client\Scripts\python.exe" -m pip install -r llm/voice/requirements-client.txt
& "$env:USERPROFILE\venvs\p-project-voice-client\Scripts\python.exe" -m llm.voice.client --list-devices
& "$env:USERPROFILE\venvs\p-project-voice-client\Scripts\python.exe" -m llm.voice.client --seconds 60
```

Run from the repository root. Use `--device <index>` to select a microphone.
The client waits for `ready` before opening the microphone. Speak naturally and
pause to finish an utterance. Ctrl+C stops capture, sends queued audio and `stop`,
then waits for remaining transcripts and `finished`. The default capture limit
is 60 seconds. Capture/queue overflow is reported as an error, not hidden.

The default endpoint is `ws://127.0.0.1:8001/internal/voice/stream`; use `--url`
to change it. Run only when ready to send microphone audio to the chosen server.
No frontend, emulator, or backend is started by this client.

For repeatable **simulated live input**, use an uncompressed mono 16 kHz 16-bit
WAV file. Packets are paced by their audio duration, including the final packet:

```powershell
python -m llm.voice.client --wav scenario.wav
```

If FFmpeg is already installed, convert a recording explicitly, retaining the
original file:

```bash
ffmpeg -i original.m4a -ac 1 -ar 16000 -c:a pcm_s16le scenario.wav
```

The replay mode is not evidence that live microphone capture works. Compare
identical scenario audio across model configurations, then test live microphones,
unseen speakers, background noise, long conversations, and concurrent sessions.

## WebSocket protocol v1

Endpoint: `/internal/voice/stream`. Connect once per recording session.

1. Send a UTF-8 JSON text message (at most 4096 bytes):

```json
{"type":"start","session_id":"voice-001","encoding":"pcm_s16le","sample_rate":16000,"channels":1}
```

`session_id` is 1-64 ASCII letters, digits, underscores or hyphens. An active ID
cannot be reused. Additional start fields and incompatible formats are rejected.

2. Wait for `ready`; loading the model can take time:

```json
{"type":"ready","session_id":"voice-001","encoding":"pcm_s16le","sample_rate":16000,"channels":1,"mode":"utterance_final","vad":"rms_gate","max_packet_bytes":64000,"silence_ms":700,"max_utterance_ms":15000}
```

3. Send **binary** signed int16 little-endian mono PCM, nominally 200 ms / 6400
bytes per message. No WAV header, base64 wrapper, M4A or MP3. Each message must
contain whole int16 samples. Packet sizes may vary up to the advertised limit.

4. Results arrive while recording continues:

```json
{"type":"transcript","session_id":"voice-001","utterance_id":1,"text":"인식한 문장","is_final":true,"audio_start_ms":0,"audio_end_ms":2400,"end_reason":"silence","metrics":{"queue_ms":0,"gpu_wait_ms":0,"inference_ms":300,"segment_to_result_ms":300,"audio_ms":2400,"rtf":0.125}}
```

Times shown above are illustrative, not measured performance. Audio offsets
refer to the received sample stream, not wall-clock capture timestamps.
`end_reason` is `silence`, `max_duration`, or `stop`. The RMS gate uses 20 ms
frames independent of transport boundaries. Silent-only sessions produce no
transcripts; an empty ASR transcript is allowed and should be investigated.

5. Send exactly `{"type":"stop"}` after the final binary packet. The server
flushes sub-frame audio, finishes queued segments, sends a `finished` event with
audio byte/transcript counts, and closes with code 1000. Disconnect without stop
abandons buffered/queued audio; it is not a successful completion.

Errors use `{"type":"error","session_id":"voice-001","code":"...","message":"..."}`.
Protocol errors close with 1008; overload, loading/drain/queue limits with 1013;
ASR failures with 1011. On an error, stop sending; do not blindly retry or append
partial transcripts to a new session as though the recording were complete.

## Timing, limits, and next steps

The default silence delay is already part of end-to-end latency. `inference_ms`
measures the model call; `gpu_wait_ms` measures waiting for the shared GPU lock;
`segment_to_result_ms` measures server queueing plus inference after segment
completion. RTF is inference time / segment audio duration; RTF < 1 alone does
not guarantee acceptable warning latency. Network/capture/display time and
silence detection must be measured separately on the laptop/app.

Configuration uses `VOICE_` environment variables (see `config.py`). Important
defaults: `SILENCE_MS=700`, `RMS_THRESHOLD=0.015`, `PRE_ROLL_MS=200`,
`MAX_UTTERANCE_MS=15000`, `MAX_PACKET_BYTES=64000`, `MAX_SESSIONS=4`,
`QUEUE_SIZE=2`, `MAX_SESSION_SECONDS=1800`, `IDLE_TIMEOUT=30`,
`MODEL_LOAD_TIMEOUT=180`, `INFERENCE_WAIT_TIMEOUT=30`, `DRAIN_TIMEOUT=120`.
No guarantees about four simultaneous real-time streams are implied by the
session cap. Use a single client first and inspect backlog/latency.

Cancelling a session cannot interrupt a running CUDA operation. Its inference
lock stays held until that operation really completes; transcripts are not sent
to a disconnected client. A hung GPU operation may require process restart.
Timeouts are failure/cleanup controls, not a hard real-time guarantee.

The next milestones are a more robust VAD, genuine incremental ASR (the official
Qwen vLLM streaming API is a different backend), authenticated backend relaying,
and evaluation of the complete capture-to-warning path.

## Submitted voice model integration

The runtime connects the existing Qwen ASR to the team's frozen
`voice-learned-early-dual-v1` classifier. Its weights and stage policy are unchanged.
Start the risk worker in the GPU environment containing PyTorch, Transformers,
scikit-learn and joblib, with the additional `requirements-risk.txt` packages:

```bash
VOICE_MODEL_DEVICE=cuda python -m uvicorn llm.voice.risk_app:app --host 127.0.0.1 --port 8005
```

Startup warms the pinned A.X encoder; the first run downloads its model files.
Keep the existing ASR on port 8001. The lightweight `llm.app:app` on port 8003
serves URL/SMS and proxies voice risk/file requests to port 8005. It does not need
PyTorch. All three services bind to GPU loopback. Only ports 8001 and 8003 need
the existing SSH forwards to the laptop.

The laptop backend uses the three `VOICE_*_URL` variables in
`backend/api_server/.env.example`. Set them when using remote voice inference.
Without `VOICE_RISK_URL`, live chunks use develop's existing local A.X classifier;
without `VOICE_ANALYSIS_URL`, uploaded files retain the team's local analyzer.

For the laptop backend, set process environment variables explicitly (example):

```powershell
$env:AI_SERVER_URL = "http://127.0.0.1:8003"
$env:VOICE_WS_URL = "ws://127.0.0.1:8001/internal/voice/stream"
$env:VOICE_RISK_URL = "http://127.0.0.1:8003/internal/voice/risk"
$env:VOICE_ANALYSIS_URL = "http://127.0.0.1:8003/internal/voice/file"
python -m backend.api_server.main --port 18000
```

For each finalized transcript, the backend submits session ID, increasing
utterance ID and text to `POST /internal/voice/risk`. Chunk responses include
`utterances`, `score`, `alert_stage`, `risk_utterance_id` and `analysis_status`.
Use `alert_stage` (`none`, `caution`, `emergency`) for warnings: the score is not
a calibrated probability, and rules can escalate independently. `none` means
no warning observed, not a safety verdict. New recordings reset session state.
Failed classification is reported as `risk_error`; missing utterances produce
`analysis_status=partial`. Stop closes the session, and abandoned state expires.

Uploaded-file analysis reuses Qwen through the existing ASR WebSocket and returns
the team's stored-result schema. Synthetic-file smoke tests establish connectivity,
not live microphone accuracy or an end-to-end latency guarantee.

## Automated checks

Protocol/segmentation tests inject fake ASR; no microphone, model downloads or
GPU is used:

```bash
python -m unittest discover -s tests -p 'test_voice*.py' -v
```

Real GPU and live microphone tests must be run separately using the commands
above. Do not describe fake-ASR test results as measured Qwen performance.
