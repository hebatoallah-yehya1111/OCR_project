"""Checks on the model output. Flags never delete data: they mark pages for review."""
import re
import zlib

from .schema import PageExtraction

# A page with any of these is marked quality = "review" and kept out of the training file.
SEVERE = {"no_content", "blank_with_content", "bbox_invalid", "repetition_loop",
          "plate_without_figures", "price_list_without_table", "table_ragged",
          "suspect_f_for_s", "table_cell_layout_noise"}


# Words that only appear when a long s was read as f (not English words).
F_FOR_S = {"fome", "fuch", "thefe", "thofe", "fince", "falt", "falts", "faline", "moft", "muft",
           "alfo", "fo", "faid", "fubftance", "fubftances", "befides", "whofe", "fhall", "fhould",
           "fhew", "ufed", "ufe", "itfelf", "himfelf", "themfelves", "becaufe", "caufe", "fubject"}


def check(ex: PageExtraction) -> list[str]:
    flags: list[str] = []
    text_chars = sum(len(b.text) for b in ex.blocks)

    if ex.page_type == "blank":
        if text_chars > 20 or ex.tables or ex.figures:
            flags.append("blank_with_content")
    elif not (ex.blocks or ex.tables or ex.figures):
        flags.append("no_content")

    if ex.page_type == "plate" and not ex.figures:
        flags.append("plate_without_figures")
    if ex.page_type == "price_list" and not ex.tables:
        flags.append("price_list_without_table")

    for i, f in enumerate(ex.figures):
        y0, x0, y1, x1 = f.bbox
        if not all(0 <= v <= 1000 for v in f.bbox) or y1 <= y0 or x1 <= x0:
            flags.append(f"bbox_invalid:{i}")
        if not f.label:
            flags.append(f"figure_without_label:{i}")

    for i, t in enumerate(ex.tables):
        if not t.rows:
            flags.append(f"table_empty:{i}")
            continue
        widths = {len(r) for r in t.rows}
        if t.columns:
            widths.add(len(t.columns))
        if len(widths) > 1:
            flags.append(f"table_ragged:{i}")

    seen: dict[str, int] = {}
    for b in ex.blocks:
        if not b.text.strip():
            flags.append("empty_block")
        key = b.text.strip()
        if len(key) > 20:
            seen[key] = seen.get(key, 0) + 1
        raw = b.text.encode()
        if len(raw) > 300 and len(zlib.compress(raw)) / len(raw) < 0.1:
            flags.append("repetition_loop")
    if any(n >= 3 for n in seen.values()):
        flags.append("repeated_blocks")

    words = re.findall(r"[a-z]+", " ".join(b.text for b in ex.blocks).lower())
    if sum(w in F_FOR_S for w in words) >= 3:
        flags.append("suspect_f_for_s")

    if len(ex.uncertain) >= 5:
        flags.append("many_uncertain")
    return sorted(set(flags))


def quality(flags: list[str]) -> str:
    base = {f.split(":")[0] for f in flags}
    return "review" if base & SEVERE else "ok"
