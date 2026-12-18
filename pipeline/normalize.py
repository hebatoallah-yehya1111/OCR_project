"""Deterministic clean-up after the model answers. Every change is logged in `normalizations`."""
import re
from collections import Counter

from .schema import PageExtraction

FRACTIONS = {("1", "2"): "½", ("1", "4"): "¼", ("3", "4"): "¾", ("1", "3"): "⅓",
             ("2", "3"): "⅔", ("1", "8"): "⅛", ("3", "8"): "⅜", ("5", "8"): "⅝", ("7", "8"): "⅞"}
LATEX_FRAC = re.compile(r"\$?(\d*)\s*\\[dt]?frac\{(\d+)\}\{(\d+)\}\$?")
PRICE_COLUMNS = ["item_no", "description", "price"]
SLASH_FRAC = re.compile(r"(?<![\d/])(?:(\d+) ?)?(1/2|1/4|3/4|1/3|2/3|1/8|3/8|5/8|7/8)(?![\d/])")
FRAC_CHARS = "½¼¾⅓⅔⅛⅜⅝⅞"
SPACED_CAPS = re.compile(r"^(?:[A-Z] ){2,}[A-Z]$")
LEADERS = re.compile(r"\s*\.{2,}\s*$")


def _frac(m: re.Match) -> str:
    whole, num, den = m.groups()
    char = FRACTIONS.get((num, den))
    return whole + char if char else (f"{whole} " if whole else "") + f"{num}/{den}"


def looks_like_signature(text: str) -> bool:
    """Printer's signatures: 'D d 2', 'B 3', 'Dd'. A real catchword such as 'By' does not match."""
    t = text.strip()
    if re.search(r"\d", t):
        return True
    letters = t.replace(" ", "")
    return len(letters) == 2 and letters.isalpha() and letters[0].lower() == letters[1].lower()


def normalize(ex: PageExtraction) -> tuple[PageExtraction, list[str]]:
    notes: Counter = Counter()

    def clean(s: str | None) -> str | None:
        if s is None:
            return None
        if "ſ" in s:
            notes["long_s_replaced"] += s.count("ſ")
            s = s.replace("ſ", "s")
        if re.search(r"\\u[0-9a-fA-F]{4}", s):
            s, n = re.subn(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
            notes["unicode_escape_decoded"] += n
        s, n = LATEX_FRAC.subn(_frac, s)
        notes["latex_fraction_fixed"] += n
        s, n = SLASH_FRAC.subn(
            lambda m: (m.group(1) or "") + FRACTIONS[tuple(m.group(2).split("/"))], s)
        notes["slash_fraction_converted"] += n
        s, n = re.subn(f"(\\d) ([{FRAC_CHARS}])", r"\1\2", s)   # "6 ½" -> "6½"
        notes["fraction_space_removed"] += n
        return s

    def clean_cell(s: str | None) -> str | None:
        s = clean(s)
        if s is None:
            return None
        if s.count("\n") >= 3 or re.search(r" {4,}", s):
            notes["cell_layout_noise"] += 1          # model copied page layout into a cell
        s2 = LEADERS.sub("", s)
        if s2 != s:
            notes["dot_leader_stripped"] += 1
        s3 = re.sub(r"\s+", " ", s2).strip()
        if s3 != s2:
            notes["cell_whitespace_collapsed"] += 1
        return s3

    for b in ex.blocks:
        b.text = clean(b.text)
    for t in ex.tables:
        t.title = clean(t.title)
        t.columns = [clean_cell(c) for c in t.columns]
        t.rows = [[clean_cell(c) for c in row] for row in t.rows]
    for f in ex.figures:
        f.description = clean(f.description)
        f.label = clean(f.label)
    for s in ex.symbols:
        s.sign, s.word = clean(s.sign), clean(s.word)
    ex.uncertain = [clean(u) for u in ex.uncertain]
    ex.printed_page_number = clean(ex.printed_page_number)

    pn = (ex.printed_page_number or "").strip().strip(".")
    if pn:
        kept = [b for b in ex.blocks
                if not (b.type in ("running_header", "other") and b.text.strip().strip(".") == pn)]
        if len(kept) != len(ex.blocks):
            notes["page_number_block_removed"] += len(ex.blocks) - len(kept)
            ex.blocks = kept

    for b in ex.blocks[:2]:                           # guide word in spaced capitals at the top
        if b.type == "heading" and SPACED_CAPS.match(b.text.strip()):
            b.type = "running_header"
            notes["spaced_caps_retyped_header"] += 1

    for b in ex.blocks:
        if b.type == "catchword" and looks_like_signature(b.text):
            b.type = "signature"
            notes["catchword_retyped_signature"] += 1

    for t in ex.tables:
        if t.kind == "price_list" and len(t.columns) == 3 and t.columns != PRICE_COLUMNS:
            t.columns = list(PRICE_COLUMNS)
            notes["price_columns_renamed"] += 1

    return ex, [f"{k}:{v}" for k, v in sorted(notes.items()) if v]
