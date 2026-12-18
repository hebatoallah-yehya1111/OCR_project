"""Pick 10 pages for the manual evaluation and build eval/review.html.
Usage: python eval_sample.py [--pages out/pages.jsonl] [--scans scans] [--seed 7]
Fill eval/scores.csv by eye, then run: python eval_sample.py --summarize
"""
import argparse, base64, csv, html, io, json, random
from pathlib import Path
from PIL import Image, ImageDraw

SCORE_COLS = ["page_id", "page_type", "text_ok_0_5", "block_types_ok_0_5", "tables_ok_0_5",
              "figures_ok_0_5", "symbols_ok_0_5", "missing_or_invented", "notes"]


def pick(rows, seed):
    rnd = random.Random(seed)
    ok = [r for r in rows if r.get("status") in ("ok", "blank")]
    chosen = []

    def take(cond, n=1, label=""):
        pool = [r for r in ok if cond(r) and r["page_id"] not in {c[0]["page_id"] for c in chosen}]
        rnd.shuffle(pool)
        for r in pool[:n]:
            chosen.append((r, label))

    take(lambda r: r.get("page_type") == "text" and r["quality"] == "ok" and
         any(b["type"] == "footnote" for b in r["blocks"]), 1, "text with footnotes")
    take(lambda r: r.get("page_type") == "text" and r["quality"] == "ok", 1, "plain text")
    take(lambda r: r.get("page_type") == "price_list" and r["quality"] == "ok", 2, "price list (ok)")
    take(lambda r: r.get("page_type") == "plate" and r["figures"], 1, "plate / figures")
    take(lambda r: r.get("page_type") in ("symbols",), 1, "symbols")
    take(lambda r: r.get("page_type") in ("index",), 1, "index")
    take(lambda r: r.get("page_type") == "blank", 1, "blank")
    take(lambda r: r["quality"] == "review", 3, "flagged review")
    take(lambda r: r["page_id"] in ("scan_012", "scan_263"), 2, "was failing (recitation)")
    # fill up to 10 with anything else
    take(lambda r: True, max(0, 10 - len(chosen)), "random")
    return chosen[:10]


def draw_boxes(img, figs):
    d = ImageDraw.Draw(img)
    for i, f in enumerate(figs, 1):
        x0, y0, x1, y1 = f["bbox_px"]
        d.rectangle([x0, y0, x1, y1], outline=(220, 30, 30), width=5)
        d.text((x0 + 8, y0 + 8), str(i), fill=(220, 30, 30))
    return img


def b64(img, w=900):
    img = img.copy(); img.thumbnail((w, 2000))
    buf = io.BytesIO(); img.convert("RGB").save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()


def render(r, label, scans):
    img = Image.open(scans / r["source_file"]).convert("RGB")
    img = draw_boxes(img, r.get("figures", []))
    e = html.escape
    parts = [f"<h2>{e(r['page_id'])} <small>{e(label)} | type={e(str(r.get('page_type')))} | "
             f"quality={e(r['quality'])} {e(str(r['quality_flags']))} | model={e(str(r.get('model')))}</small></h2>",
             "<div class=row><div class=img><img src='data:image/jpeg;base64,%s'></div><div class=txt>" % b64(img)]
    for b in r.get("blocks", []):
        parts.append(f"<p><b>[{e(b['type'])}]</b> {e(b['text'])}</p>")
    for t in r.get("tables", []):
        parts.append(f"<p><b>[table: {e(str(t.get('kind')))}]</b> cols={e(str(t['columns']))}</p><table>")
        for row in t["rows"]:
            parts.append("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in row) + "</tr>")
        parts.append("</table>")
    for i, f in enumerate(r.get("figures", []), 1):
        parts.append(f"<p><b>[figure {i}]</b> label={e(str(f.get('label')))} bbox={f.get('bbox_px')} - {e(f['description'])}</p>")
    for s in r.get("symbols", []):
        parts.append(f"<p><b>[symbol]</b> {e(json.dumps(s, ensure_ascii=False))}</p>")
    if r.get("uncertain"):
        parts.append(f"<p><b>[uncertain]</b> {e(json.dumps(r['uncertain'], ensure_ascii=False))}</p>")
    parts.append("</div></div><hr>")
    return "\n".join(parts)


def summarize(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for col in SCORE_COLS[2:7]:
        vals = [float(r[col]) for r in rows if r[col].strip() != ""]
        if vals:
            print(f"{col:22s} mean {sum(vals)/len(vals):.2f}/5  (n={len(vals)}, min={min(vals)})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="out/pages.jsonl"); ap.add_argument("--scans", default="scans")
    ap.add_argument("--seed", type=int, default=7); ap.add_argument("--summarize", action="store_true")
    a = ap.parse_args()
    out = Path("eval"); out.mkdir(exist_ok=True)
    if a.summarize:
        return summarize(out / "scores.csv")
    rows = [json.loads(l) for l in open(a.pages, encoding="utf-8")]
    chosen = pick(rows, a.seed)
    css = ("body{font-family:sans-serif;margin:20px}.row{display:flex;gap:20px}.img{flex:0 0 45%}"
           ".img img{width:100%}.txt{flex:1;font-size:13px}table{border-collapse:collapse}"
           "td{border:1px solid #aaa;padding:2px 5px;font-size:12px}small{font-weight:normal;color:#555}")
    body = "\n".join(render(r, l, Path(a.scans)) for r, l in chosen)
    (out / "review.html").write_text(f"<meta charset=utf-8><style>{css}</style>{body}", encoding="utf-8")
    if not (out / "scores.csv").exists():
        with open(out / "scores.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(SCORE_COLS)
            for r, _ in chosen:
                w.writerow([r["page_id"], r.get("page_type")] + [""] * 7)
    print("selected:", [(r["page_id"], l) for r, l in chosen])
    print("open eval/review.html, fill eval/scores.csv (0-5), then: python eval_sample.py --summarize")


if __name__ == "__main__":
    main()
