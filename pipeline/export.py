"""Builds pages.jsonl (every page, honest status) and train.jsonl (only pages that passed checks)."""
import json
from pathlib import Path

from .prompts import PROMPT
from .store import Store

TARGET_KEYS = ["page_type", "printed_page_number", "blocks", "tables", "figures", "symbols"]


def export_all(cfg, page_paths: list[Path]) -> dict:
    store = Store(cfg.output_dir)
    out = Path(cfg.output_dir)
    n_pages = n_train = 0
    with open(out / "pages.jsonl", "w", encoding="utf-8") as pj, \
         open(out / "train.jsonl", "w", encoding="utf-8") as tj:
        for path in page_paths:
            pid = path.stem
            rec = store.load_page(pid) or store.load_failure(pid) or \
                {"page_id": pid, "source_file": path.name, "status": "not_processed"}
            pj.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_pages += 1
            if rec.get("status") == "ok" and rec.get("quality") == "ok":
                target = {k: rec[k] for k in TARGET_KEYS}
                for fig in target["figures"]:
                    fig.pop("bbox_px", None)
                row = {
                    "image": str(path),
                    "messages": [
                        {"role": "user", "content": [{"type": "image"},
                                                     {"type": "text", "text": PROMPT}]},
                        {"role": "assistant", "content": json.dumps(target, ensure_ascii=False)},
                    ],
                }
                tj.write(json.dumps(row, ensure_ascii=False) + "\n")
                n_train += 1
    return {"pages_jsonl": n_pages, "train_jsonl": n_train}
