"""Re-applies normalize + validate to pages already saved, without calling the model again."""
import json

from . import validate
from .normalize import normalize
from .schema import PageExtraction
from .store import Store

KEYS = ["page_type", "printed_page_number", "blocks", "tables", "figures", "symbols", "uncertain"]


def renormalize_all(cfg) -> int:
    store = Store(cfg.output_dir)
    changed = 0
    for path in sorted(store.pages.glob("*.json")):
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("status") != "ok":
            continue
        ex = PageExtraction.model_validate({k: rec[k] for k in KEYS})
        ex, notes = normalize(ex)
        data = ex.model_dump()
        w, h = rec["image"]["width"], rec["image"]["height"]
        for fig in data["figures"]:
            y0, x0, y1, x1 = fig["bbox"]
            fig["bbox_px"] = [round(x0 / 1000 * w), round(y0 / 1000 * h),
                              round(x1 / 1000 * w), round(y1 / 1000 * h)]
        flags = set(validate.check(ex))
        old_notes = rec.get("normalizations", [])
        if any(x.startswith("cell_layout_noise") for x in old_notes + notes):
            flags.add("table_cell_layout_noise")        # the noise was seen on the first pass
        flags = sorted(flags)
        new = {**rec, **data, "quality_flags": flags, "quality": validate.quality(flags),
               "normalizations": old_notes + [f"re:{x}" for x in notes]}
        if new != rec:
            store._write_atomic(path, json.dumps(new, ensure_ascii=False, indent=1))
            changed += 1
    return changed
