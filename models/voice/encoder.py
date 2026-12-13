"""Frozen public A.X encoder used by submission inference."""
import time
import numpy as np

class FrozenAX:
    def __init__(self, model_id, revision, device, batch_size=8):
        import torch
        from transformers import AutoConfig, AutoModel, AutoTokenizer
        self.torch, self.device, self.batch_size = torch, device, batch_size
        config = AutoConfig.from_pretrained(model_id, revision=revision)
        config.reference_compile = False
        self.model = AutoModel.from_pretrained(model_id, revision=revision, config=config,
                                              attn_implementation="sdpa", dtype=torch.float32).to(device)
        self.model.requires_grad_(False)
        self.model.eval()
        self.tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
        self.token_limit = config.max_position_embeddings
        self.maximum_tokens_seen = 0
        self.cache = {}

    def synchronize(self):
        if self.device == "mps":
            self.torch.mps.synchronize()
        elif self.device == "cuda":
            self.torch.cuda.synchronize()

    def encode(self, texts):
        torch = self.torch
        missing = list(dict.fromkeys(t for t in texts if t not in self.cache))
        started = time.perf_counter()
        with torch.inference_mode():
            for offset in range(0, len(missing), self.batch_size):
                batch = missing[offset:offset + self.batch_size]
                tokens = self.tokenizer(batch, padding=True, truncation=False, return_tensors="pt",
                                        return_special_tokens_mask=True)
                length = tokens["input_ids"].shape[1]
                self.maximum_tokens_seen = max(self.maximum_tokens_seen, length)
                if length > self.token_limit:
                    raise ValueError("Character window exceeds encoder token limit; no silent truncation")
                content = (tokens["attention_mask"] * (1 - tokens["special_tokens_mask"])).to(self.device)
                # This tokenizer also returns token_type_ids, unsupported by ModernBERT.
                inputs = {k: tokens[k].to(self.device) for k in ("input_ids", "attention_mask")}
                states = self.model(**inputs).last_hidden_state
                pooled = (states * content[..., None]).sum(1) / content.sum(1, keepdim=True).clamp_min(1)
                pooled = torch.nn.functional.normalize(pooled, p=2, dim=1).cpu().numpy()
                self.cache.update(zip(batch, pooled))
                if len(missing) > 500 and offset % (self.batch_size * 50) == 0:
                    print(f"A.X features {min(offset+self.batch_size,len(missing))}/{len(missing)} "
                          f"({time.perf_counter()-started:.1f}s)", flush=True)
        return np.stack([self.cache[t] for t in texts])
