"""Live microphone / real-time-paced WAV client; no microphone opened on import."""

import argparse
import asyncio
import json
import signal
import sys
import time
import uuid
import wave
from array import array

SAMPLE_RATE = 16000
PACKET_SAMPLES = 3200  # 200 ms


def validate_wav(audio):
    if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (1, 2, SAMPLE_RATE, "NONE"):
        raise ValueError("Replay requires uncompressed mono 16kHz 16-bit PCM WAV")


async def replay(path, stopped):
    with wave.open(str(path), "rb") as audio:
        validate_wav(audio)
        deadline = time.perf_counter()
        while not stopped.is_set():
            pcm = audio.readframes(PACKET_SAMPLES)
            if not pcm:
                break
            # Send after capture-equivalent time, including the final short packet.
            deadline += len(pcm) / (SAMPLE_RATE * 2)
            try:
                await asyncio.wait_for(stopped.wait(), max(0, deadline - time.perf_counter()))
                break
            except TimeoutError:
                pass
            yield pcm


async def microphone(device, seconds, stopped):
    import sounddevice as sd

    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=10)  # At most two seconds of captured audio.
    errors = []
    accepting = True

    def offer(pcm, status):
        if not accepting or errors:
            return
        if status:
            errors.append(RuntimeError(f"Microphone capture failed: {status}"))
            stopped.set()
            return
        try:
            queue.put_nowait(pcm)
        except asyncio.QueueFull:
            errors.append(RuntimeError("Microphone send queue overflow; audio was not silently dropped"))
            stopped.set()

    def callback(indata, frames, timing, status):
        pcm = bytes(indata)
        if sys.byteorder != "little":
            samples = array("h", pcm)
            samples.byteswap()
            pcm = samples.tobytes()
        loop.call_soon_threadsafe(offer, pcm, str(status) if status else "")

    deadline = time.perf_counter() + seconds
    stream = sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=PACKET_SAMPLES,
                               channels=1, dtype="int16", device=device, callback=callback)
    try:
        with stream:
            while not stopped.is_set() and time.perf_counter() < deadline:
                try:
                    pcm = await asyncio.wait_for(queue.get(), min(0.25, max(0.001, deadline - time.perf_counter())))
                except TimeoutError:
                    continue
                yield pcm
        # Context exit stops capture; deliver all packets already accepted by the loop.
        await asyncio.sleep(0)
        accepting = False
        while not queue.empty():
            yield queue.get_nowait()
        if errors:
            raise errors[0]
    finally:
        accepting = False


async def run(args):
    from websockets.asyncio.client import connect

    stopped = asyncio.Event()
    old_handler = signal.getsignal(signal.SIGINT)
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    # Proxy discovery is disabled for a local SSH endpoint. Opt in explicitly if needed.
    connection_options = dict(max_size=262144, max_queue=8, compression=None, close_timeout=5)
    # websockets >= 15 supports the proxy keyword; it is optional in older versions.
    import inspect
    if "proxy" in inspect.signature(connect).parameters:
        connection_options["proxy"] = None
    try:
        async with connect(args.url, **connection_options) as websocket:
            await websocket.send(json.dumps({"type": "start", "session_id": args.session_id,
                                             "encoding": "pcm_s16le", "sample_rate": SAMPLE_RATE, "channels": 1}))
            ready = json.loads(await asyncio.wait_for(websocket.recv(), args.ready_timeout))
            print(json.dumps(ready, ensure_ascii=False), flush=True)
            if ready.get("type") != "ready":
                raise RuntimeError("Server did not accept the session")

            async def display():
                async for raw in websocket:
                    event = json.loads(raw)
                    print(json.dumps(event, ensure_ascii=False), flush=True)
                    if event.get("type") == "error":
                        raise RuntimeError(f"Server error: {event.get('code')}")
                    if event.get("type") == "finished":
                        return
                raise RuntimeError("Server disconnected before finished")

            async def send():
                print("SIMULATED live input: WAV replay" if args.wav else "LIVE microphone; Ctrl+C stops capture and flushes results", flush=True)
                source = replay(args.wav, stopped) if args.wav else microphone(args.device, args.seconds, stopped)
                try:
                    async for pcm in source:
                        await asyncio.wait_for(websocket.send(pcm), 5)
                finally:
                    await source.aclose()
                await websocket.send(json.dumps({"type": "stop"}))

            sender = asyncio.create_task(send())
            reader = asyncio.create_task(display())
            tasks = [sender, reader]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                if reader in done:
                    await reader
                    if not sender.done():
                        raise RuntimeError("Server finished before local audio transmission ended")
                await sender
                await asyncio.wait_for(reader, args.drain_timeout)
            finally:
                stopped.set()
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        signal.signal(signal.SIGINT, old_handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="ws://127.0.0.1:8001/internal/voice/stream")
    parser.add_argument("--session-id", default="voice-" + uuid.uuid4().hex)
    parser.add_argument("--wav", help="Replay a PCM WAV at real-time cadence; not live capture")
    parser.add_argument("--device", type=int, help="Microphone index from --list-devices")
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--seconds", type=float, default=60, help="Maximum live capture seconds")
    parser.add_argument("--ready-timeout", type=float, default=240)
    parser.add_argument("--drain-timeout", type=float, default=130)
    args = parser.parse_args()
    if min(args.seconds, args.ready_timeout, args.drain_timeout) <= 0:
        parser.error("Duration and timeouts must be positive")
    if args.wav:
        with wave.open(args.wav, "rb") as audio:
            validate_wav(audio)
    if args.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    try:
        asyncio.run(run(args))
    except (OSError, ValueError, RuntimeError, TimeoutError, ImportError) as error:
        raise SystemExit(str(error))


if __name__ == "__main__":
    main()
