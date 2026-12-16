"""Summary of a run, computed from the files on disk (so it is right after resumes too)."""
import json
from collections import Counter
from pathlib import Path

from .store import Store


def summarize(cfg, page_ids: list[str]) -> dict:
    store = Store(cfg.output_dir)
    status, quality, flags = Counter(), Counter(), Counter()
    tok_in = tok_out = attempts = 0
    for pid in page_ids:
        rec = store.load_page(pid)
        if rec:
            status[rec["status"]] += 1
            quality[rec.get("quality", "?")] += 1
            for f in rec.get("quality_flags", []):
                flags[f.split(":")[0]] += 1
            tok_in += rec.get("usage", {}).get("input_tokens", 0)
            tok_out += rec.get("usage", {}).get("output_tokens", 0)
            attempts += rec.get("attempts", 0)
        elif store.load_failure(pid):
            status["failed"] += 1
        else:
            status["not_processed"] += 1
    cost = None
    if cfg.price_in is not None and cfg.price_out is not None:
        cost = round(tok_in / 1e6 * cfg.price_in + tok_out / 1e6 * cfg.price_out, 4)
    summary = {
        "pages": len(page_ids), "status": dict(status), "quality": dict(quality),
        "flags": dict(flags), "input_tokens": tok_in, "output_tokens": tok_out,
        "estimated_cost": cost if cost is not None else "set pricing in config.yaml",
        "note": "tokens count only successful final calls plus retries inside them; "
                "tokens of attempts that failed before any answer are not included",
    }
    Path(cfg.output_dir, "summary.json").write_text(json.dumps(summary, indent=1))
    return summary
