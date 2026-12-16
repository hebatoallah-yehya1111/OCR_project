"""Runs all pages, in parallel, and resumes from what is already on disk."""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .client import make_client
from .errors import Fatal
from .extract import RateLimiter, process_page
from .prompts import PROMPT_VERSION
from .store import Store

log = logging.getLogger("pipeline")
IMAGE_EXT = {".jpg", ".jpeg", ".png"}


def list_pages(input_dir: str) -> list[Path]:
    return sorted(p for p in Path(input_dir).iterdir() if p.suffix.lower() in IMAGE_EXT)


def run_pipeline(cfg, client=None, limit: int | None = None, only: set | None = None) -> dict:
    pages = list_pages(cfg.input_dir)
    if only:
        pages = [p for p in pages if p.stem in only]
    if limit:
        pages = pages[:limit]
    store = Store(cfg.output_dir)
    todo, gave_up = [], []
    for p in pages:
        if store.is_done(p.stem, PROMPT_VERSION):
            continue
        if store.total_attempts(p.stem) >= cfg.max_total_attempts:
            gave_up.append(p.stem)
            continue
        todo.append(p)
    log.info("%d pages total, %d already done, %d to do, %d given up",
             len(pages), len(pages) - len(todo) - len(gave_up), len(todo), len(gave_up))

    counts = {"ok": 0, "blank": 0, "failed": 0, "failed_quota": 0, "skipped": 0}
    if not todo:
        return {"counts": counts, "gave_up": gave_up, "aborted": None}

    client = client or make_client(cfg)
    limiter = RateLimiter(cfg.requests_per_minute if cfg.provider != "mock" else 0)
    abort = threading.Event()
    fatal_msg = None
    quota_streak = 0
    pool = ThreadPoolExecutor(max_workers=max(1, cfg.workers))
    futures = {pool.submit(process_page, p, cfg, client, store, limiter, abort): p for p in todo}
    try:
        for fut in as_completed(futures):
            name = futures[fut].stem
            try:
                status = fut.result()
            except Fatal as exc:
                fatal_msg = str(exc)
                abort.set()
                log.error("Stopping the run: %s", exc)
                continue
            counts[status] = counts.get(status, 0) + 1
            log.info("%s -> %s", name, status)
            quota_streak = quota_streak + 1 if status == "failed_quota" else 0
            if quota_streak >= cfg.quota_stop_after and not abort.is_set():
                fatal_msg = ("Rate limits keep rejecting requests (the daily quota may be used up). "
                             "Wait and run the same command again; these failures were not counted "
                             "against the pages.")
                abort.set()
                log.error(fatal_msg)
    except KeyboardInterrupt:
        abort.set()
        pool.shutdown(wait=False, cancel_futures=True)
        log.warning("Interrupted. Finished pages are saved; run the same command to continue.")
        raise
    pool.shutdown(wait=True)
    return {"counts": counts, "gave_up": gave_up, "aborted": fatal_msg}
