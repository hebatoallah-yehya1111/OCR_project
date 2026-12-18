"""Model clients. Every client has the same method: generate(image_bytes, prompt, schema)."""
import json
import os
import random
import threading

from .errors import CallTimeout, Fatal, RateLimited, Transient


class GeminiClient:
    def __init__(self, model: str, timeout_s: float):
        if model in ("", "SET_ME"):
            raise Fatal("No model set. Run `python list_models.py` and put a name in config.yaml.")
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise Fatal("GEMINI_API_KEY is not set (see .env.example).")
        from google import genai            # imported here so mock mode needs no SDK
        from google.genai import types
        self._types = types
        self.model = model
        self.client = genai.Client(
            api_key=key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000)))

    def generate(self, image_bytes: bytes, prompt: str, schema=None):
        t = self._types
        config_kwargs = {"response_mime_type": "application/json", "temperature": 0.0}
        if schema is not None:
            config_kwargs["response_schema"] = schema
        try:
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[t.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"), prompt],
                config=t.GenerateContentConfig(**config_kwargs),
            )
            print(resp.text)
        except Exception as exc:            # map SDK errors to our own classes
            raise _map_error(exc) from exc
        um = getattr(resp, "usage_metadata", None)
        usage = {
            "input_tokens": int(getattr(um, "prompt_token_count", 0) or 0),
            "output_tokens": int(getattr(um, "candidates_token_count", 0) or 0),
        }
        return resp.text or "", usage


def _map_error(exc: Exception) -> Exception:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    msg = str(exc)
    low = msg.lower()
    if code == 429 or "resource_exhausted" in low or "quota" in low:
        return RateLimited(msg[:300])
    if code in (401, 403, 404) or "api key" in low or "api_key" in low:
        return Fatal(f"HTTP {code}: {msg[:300]}")
    if "timed out" in low or "timeout" in low or code == 408:
        return CallTimeout(msg[:300])
    return Transient(f"HTTP {code}: {msg[:300]}")


class MockClient:
    """Offline client for tests. It can inject the same failures a real API gives."""

    def __init__(self, fail_rate: float = 0.0, seed: int = 0):
        self.fail_rate = fail_rate
        self.rng = random.Random(seed)
        self.lock = threading.Lock()
        self.calls = 0

    def generate(self, image_bytes: bytes, prompt: str, schema=None):
        with self.lock:
            self.calls += 1
            roll = self.rng.random()
        if roll < self.fail_rate:
            kind = int(roll * 1000) % 4
            if kind == 0:
                raise RateLimited("mock 429")
            if kind == 1:
                raise CallTimeout("mock timeout")
            if kind == 2:
                raise Transient("mock 503")
            return '{"page_type": "text", "blocks": [{"type": "paragraph", "text": "cut o', {
                "input_tokens": 100, "output_tokens": 10}
        data = {
            "page_type": "plate",
            "printed_page_number": "196",
            "blocks": [{"type": "caption", "text": "B, APPARATUS FOR SPECIAL GAS ANALYSIS."}],
            "tables": [{"kind": "price_list", "columns": ["item_no", "description", "price"],
                        "rows": [["2170", "Coquillon's Apparatus", "$20.00"]]}],
            "figures": [{"description": "Gas analysis apparatus on a stand", "label": "2170",
                         "bbox": [100, 150, 300, 450]}],
            "symbols": [],
            "uncertain": [],
        }
        return json.dumps(data), {"input_tokens": 1500, "output_tokens": 400}


def make_client(cfg):
    if cfg.provider == "mock":
        return MockClient()
    if cfg.provider == "gemini":
        return GeminiClient(cfg.model, cfg.timeout_seconds)
    raise Fatal(f"Unknown provider: {cfg.provider}")
