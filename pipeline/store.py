"""Disk state. One JSON file per page, written atomically, so a crash never leaves half a page."""
import json
import os
from pathlib import Path


class Store:
    def __init__(self, out_dir: str):
        self.root = Path(out_dir)
        self.pages = self.root / "pages"
        self.failed = self.root / "failed"
        self.raw = self.root / "raw_bad_output"
        for d in (self.pages, self.failed, self.raw):
            d.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _write_atomic(path: Path, text: str):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    def load_page(self, pid: str):
        p = self.pages / f"{pid}.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None                       # damaged file counts as not done

    def is_done(self, pid: str, prompt_version: str | None = None) -> bool:
        rec = self.load_page(pid)
        if not rec or rec.get("status") not in ("ok", "blank"):
            return False
        # a page made with an older prompt is stale and gets redone
        return prompt_version is None or rec.get("prompt_version") == prompt_version

    def save_page(self, rec: dict):
        pid = rec["page_id"]
        self._write_atomic(self.pages / f"{pid}.json", json.dumps(rec, ensure_ascii=False, indent=1))
        fp = self.failed / f"{pid}.json"
        if fp.exists():
            fp.unlink()                       # page succeeded, forget the old failure

    def load_failure(self, pid: str):
        p = self.failed / f"{pid}.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def total_attempts(self, pid: str) -> int:
        f = self.load_failure(pid)
        return int(f.get("total_attempts", 0)) if f else 0

    def save_failure(self, pid: str, error: str, attempts: int):
        prev = self.total_attempts(pid)
        rec = {"page_id": pid, "status": "failed", "error": error[:500],
               "total_attempts": prev + attempts}
        self._write_atomic(self.failed / f"{pid}.json", json.dumps(rec, indent=1))

    def save_raw(self, pid: str, text: str, reason: str):
        p = self.raw / f"{pid}.txt"
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(f"--- {reason[:200]}\n{text}\n")
