"""Adapter for the same pinned Transformers model used by the FSS scripts."""

import os

MODEL_ID = "Qwen/Qwen3-ASR-1.7B-hf"
MODEL_REVISION = "bcd2b5b7f32b480ab5790554cfa8347f246a14f3"


class QwenASR:
    def __init__(self):
        self.model = None
        self.processor = None

    def load(self):
        if self.model is not None:
            return
        import torch
        from transformers import AutoModelForMultimodalLM, AutoProcessor

        if not torch.cuda.is_available():
            raise RuntimeError("Qwen voice inference requires CUDA")
        # Download explicitly during setup, never implicitly on a client request.
        location = os.environ.get("VOICE_MODEL_PATH", MODEL_ID)
        common = {"local_files_only": True}
        if location == MODEL_ID:
            common["revision"] = MODEL_REVISION
        processor = AutoProcessor.from_pretrained(location, **common)
        model = AutoModelForMultimodalLM.from_pretrained(
            location, dtype=torch.float16, attn_implementation="sdpa", **common
        ).to("cuda").eval()
        self.processor = processor
        self.model = model

    def transcribe(self, pcm: bytes) -> str:
        import numpy as np
        import torch

        waveform = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        inputs = self.processor.apply_transcription_request(
            waveform, language="Korean",
            processor_kwargs={"audio_kwargs": {"sampling_rate": 16000}},
        ).to("cuda", torch.float16)
        with torch.inference_mode():
            ids = self.model.generate(**inputs, max_new_tokens=512, do_sample=False, num_beams=1)
        generated = ids[:, inputs["input_ids"].shape[1]:]
        eos = self.model.generation_config.eos_token_id
        eos_ids = set(eos if isinstance(eos, list) else [eos])
        if generated.shape[1] >= 512 and int(generated[0, -1]) not in eos_ids:
            raise RuntimeError("ASR token limit reached; refusing a truncated transcript")
        return self.processor.decode(generated, return_format="transcription_only")[0].strip()
