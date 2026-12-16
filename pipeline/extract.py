"""Per-page processing: call the model, repair bad output, retry, validate, save."""
import json
import logging
import random
import re
import threading
import time

from .errors import CallTimeout, Fatal, PageError, RateLimited, Transient
from .preprocess import prepare_image
from .prompts import PROMPT, PROMPT_VERSION, REPAIR_NOTE
from .schema import PageExtraction
from . import validate
from .normalize import normalize

log = logging.getLogger("pipeline")
SCHEMA_VERSION = 1


class RateLimiter:
    """Keeps the whole run under N requests per minute, across all threads."""

    def __init__(self, rpm: float):
        self.interval = 60.0 / rpm if rpm and rpm > 0 else 0.0
        self.lock = threading.Lock()
        self.next_time = 0.0

    def wait(self):
        if not self.interval:
            return
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_time)
            self.next_time = start + self.interval
        if start > now:
            time.sleep(start - now)


def parse_output(text: str) -> PageExtraction:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return PageExtraction.model_validate(json.loads(text))   # both errors are ValueError


def _backoff(cfg, attempt: int, rate_limited: bool) -> float:
    base = cfg.backoff_base_seconds * (4 if rate_limited else 1)
    delay = min(cfg.backoff_max_seconds, base * (2 ** (attempt - 1)))
    return delay * random.uniform(0.5, 1.0)


def extract_page(img, cfg, client, limiter, store, pid):
    prompt = PROMPT
    schema = PageExtraction if cfg.use_response_schema else None
    usage_total = {"input_tokens": 0, "output_tokens": 0}
    last_error, repaired, attempts = "no attempt made", False, 0
    events: list[str] = []                       # short reason for every failed attempt
    only_rate_limits = True
    while attempts < cfg.max_attempts:
        attempts += 1
        limiter.wait()
        try:
            text, usage = client.generate(img.jpeg_bytes, prompt, schema)
            for k in usage_total:
                usage_total[k] += usage.get(k, 0)
        except Fatal:
            raise
        except RateLimited as exc:
            last_error = f"rate limited: {exc}"
            events.append("rate_limited")
            time.sleep(_backoff(cfg, attempts, True))
            continue
        except (CallTimeout, Transient) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            events.append(type(exc).__name__)
            only_rate_limits = False
            time.sleep(_backoff(cfg, attempts, False))
            continue
        try:
            return parse_output(text), usage_total, attempts, events
        except ValueError as exc:
            last_error = f"malformed output: {str(exc)[:200]}"
            events.append("malformed_output")
            only_rate_limits = False
            store.save_raw(pid, text, last_error)
            if not repaired:                     # one repair try: show the model its own error
                prompt = PROMPT + REPAIR_NOTE.format(error=str(exc)[:400])
                repaired = True
    raise PageError(last_error, attempts, quota_only=only_rate_limits and attempts > 0)


def process_page(path, cfg, client, store, limiter, abort: threading.Event) -> str:
    pid = path.stem
    if abort.is_set():
        return "skipped"
    started = time.time()
    try:
        img = prepare_image(path, cfg.max_side, cfg.jpeg_quality)
    except Exception as exc:
        store.save_failure(pid, f"unreadable image: {exc}", 1)
        return "failed"

    base = {"page_id": pid, "source_file": path.name, "schema_version": SCHEMA_VERSION,
            "prompt_version": PROMPT_VERSION, "image": {"width": img.width, "height": img.height},
            "ink_score": round(img.ink_score, 5)}

    if cfg.blank_enabled and img.ink_score < cfg.blank_ink_threshold:
        rec = {**base, "status": "blank", "quality": "ok", "quality_flags": ["blank_by_heuristic"],
               "page_type": "blank", "blocks": [], "tables": [], "figures": [], "symbols": [],
               "uncertain": [], "usage": {"input_tokens": 0, "output_tokens": 0}, "attempts": 0}
        store.save_page(rec)
        return "blank"

    try:
        ex, usage, attempts, events = extract_page(img, cfg, client, limiter, store, pid)
    except Fatal:
        abort.set()                               # stop other workers before they start new pages
        raise
    except PageError as exc:
        # rate-limit-only failures say nothing about the page, so they do not use up its attempts
        store.save_failure(pid, str(exc), 0 if exc.quota_only else exc.attempts)
        log.warning("%s failed: %s", pid, exc)
        return "failed_quota" if exc.quota_only else "failed"
    except Exception as exc:                      # never let one page stop the run
        store.save_failure(pid, f"unexpected {type(exc).__name__}: {exc}", 1)
        log.exception("%s unexpected error", pid)
        return "failed"

    ex, notes = normalize(ex)
    data = ex.model_dump()
    for fig in data["figures"]:                   # pixel box in the original image
        y0, x0, y1, x1 = fig["bbox"]
        fig["bbox_px"] = [round(x0 / 1000 * img.width), round(y0 / 1000 * img.height),
                          round(x1 / 1000 * img.width), round(y1 / 1000 * img.height)]  # x0,y0,x1,y1
    flags = validate.check(ex)
    if any(n.startswith("cell_layout_noise") for n in notes):
        flags = sorted(set(flags) | {"table_cell_layout_noise"})
    rec = {**base, "status": "ok", "model": cfg.model, "quality": validate.quality(flags),
           "quality_flags": flags, "normalizations": notes, **data, "usage": usage,
           "attempts": attempts, "retry_log": events,
           "elapsed_s": round(time.time() - started, 1)}
    store.save_page(rec)
    return "ok"
