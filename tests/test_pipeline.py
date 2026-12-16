"""Offline tests with the mock client. They check the reliability rules, not the OCR quality."""
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from pipeline.client import MockClient
from pipeline.config import Config
from pipeline.errors import Fatal
from pipeline.export import export_all
from pipeline.runner import list_pages, run_pipeline
from pipeline.store import Store
from pipeline.validate import check, quality
from pipeline.schema import PageExtraction
from pipeline.normalize import normalize
from pipeline.errors import RateLimited, Transient


def make_images(folder: Path, n: int):
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(0)
    for i in range(1, n + 1):
        arr = (rng.random((200, 140)) * 255).astype("uint8")
        Image.fromarray(arr).convert("RGB").save(folder / f"scan_{i:03d}.jpg")


def cfg_for(tmp: Path, **kw) -> Config:
    c = Config(input_dir=str(tmp / "in"), output_dir=str(tmp / "out"), provider="mock",
               workers=3, backoff_base_seconds=0.0, backoff_max_seconds=0.0, max_attempts=3)
    for k, v in kw.items():
        setattr(c, k, v)
    return c


def test_resume_does_not_redo_finished_pages(tmp_path):
    make_images(tmp_path / "in", 12)
    cfg = cfg_for(tmp_path)
    c1 = MockClient(fail_rate=0.0)
    run_pipeline(cfg, client=c1)
    assert c1.calls == 12
    c2 = MockClient(fail_rate=0.0)
    run_pipeline(cfg, client=c2)
    assert c2.calls == 0                      # nothing left to do


def test_failures_do_not_stop_run_and_are_retried_next_run(tmp_path):
    make_images(tmp_path / "in", 20)
    cfg = cfg_for(tmp_path, max_attempts=1)   # one try per page, so many pages fail
    run_pipeline(cfg, client=MockClient(fail_rate=0.6, seed=1))
    store = Store(cfg.output_dir)
    ids = [p.stem for p in list_pages(cfg.input_dir)]
    done_first = {i for i in ids if store.is_done(i)}
    assert 0 < len(done_first) < 20           # some failed, run still finished
    c2 = MockClient(fail_rate=0.0)
    run_pipeline(cfg, client=c2)
    assert c2.calls == 20 - len(done_first)   # only the failed ones were redone
    assert all(store.is_done(i) for i in ids)


def test_page_gives_up_after_total_attempts(tmp_path):
    make_images(tmp_path / "in", 2)
    cfg = cfg_for(tmp_path, max_attempts=2, max_total_attempts=4)
    class AlwaysDown:
        def generate(self, *a, **k):
            raise Transient("503")
    for _ in range(3):
        run_pipeline(cfg, client=AlwaysDown())
    c = MockClient(fail_rate=0.0)
    res = run_pipeline(cfg, client=c)
    assert c.calls == 0 and len(res["gave_up"]) == 2


def test_fatal_error_stops_run(tmp_path):
    make_images(tmp_path / "in", 5)
    cfg = cfg_for(tmp_path, workers=1)

    class Bad:
        calls = 0

        def generate(self, *a, **k):
            Bad.calls += 1
            raise Fatal("bad key")
    res = run_pipeline(cfg, client=Bad())
    assert res["aborted"] == "bad key" and Bad.calls == 1


def test_malformed_output_is_repaired_or_recorded(tmp_path):
    make_images(tmp_path / "in", 1)
    cfg = cfg_for(tmp_path, workers=1, max_attempts=3)
    good = MockClient().generate(b"", "")[0]

    class Flaky:
        n = 0

        def generate(self, img, prompt, schema=None):
            Flaky.n += 1
            if Flaky.n == 1:
                return "not json at all", {"input_tokens": 1, "output_tokens": 1}
            assert "could not be used" in prompt     # repair note was added
            return "```json\n" + good + "\n```", {"input_tokens": 1, "output_tokens": 1}
    run_pipeline(cfg, client=Flaky())
    store = Store(cfg.output_dir)
    assert store.is_done("scan_001")
    assert (store.raw / "scan_001.txt").exists()


def test_export_keeps_every_page_and_filters_training(tmp_path):
    make_images(tmp_path / "in", 6)
    cfg = cfg_for(tmp_path, max_attempts=1)
    run_pipeline(cfg, client=MockClient(fail_rate=0.5, seed=3))
    info = export_all(cfg, list_pages(cfg.input_dir))
    assert info["pages_jsonl"] == 6
    lines = [json.loads(x) for x in open(Path(cfg.output_dir) / "pages.jsonl")]
    assert {r["status"] for r in lines} <= {"ok", "failed", "blank", "not_processed"}
    assert info["train_jsonl"] <= sum(r["status"] == "ok" for r in lines)


def test_validation_flags():
    ex = PageExtraction.model_validate({
        "page_type": "plate", "figures": [{"description": "x", "bbox": [500, 500, 400, 600]}],
        "tables": [{"columns": ["a", "b"], "rows": [["1"]]}]})
    flags = check(ex)
    assert any(f.startswith("bbox_invalid") for f in flags)
    assert any(f.startswith("table_ragged") for f in flags)
    assert quality(flags) == "review"


def _ex(**kw):
    base = {"page_type": "text"}
    base.update(kw)
    return PageExtraction.model_validate(base)


def test_normalize_long_s_fractions_page_number_signature_columns():
    ex = _ex(printed_page_number="184",
             blocks=[{"type": "running_header", "text": "184"},
                     {"type": "paragraph", "text": "the \u017ealine and 6\\frac{1}{2} in."},
                     {"type": "catchword", "text": "D d 2"}],
             tables=[{"kind": "price_list", "columns": ["Item", "Description", "Price"],
                      "rows": [["1.", "x", "5.00"]]}])
    ex.blocks[1].text = "the \u017ealine and 6\\frac{1}{2} in."
    ex.blocks[1].text = ex.blocks[1].text.replace("\u017e", "\u017f")
    out, notes = normalize(ex)
    assert [b.type for b in out.blocks] == ["paragraph", "signature"]
    assert out.blocks[0].text == "the saline and 6\u00bd in."
    assert out.tables[0].columns == ["item_no", "description", "price"]
    assert any(n.startswith("long_s_replaced") for n in notes)


def test_real_catchword_is_not_retyped():
    ex = _ex(blocks=[{"type": "catchword", "text": "By"}])
    out, _ = normalize(ex)
    assert out.blocks[0].type == "catchword"


def test_suspect_f_for_s_flag():
    ex = _ex(blocks=[{"type": "paragraph", "text": "faline fountains, fince all thefe falts"}])
    flags = check(ex)
    assert "suspect_f_for_s" in flags and quality(flags) == "review"


def test_old_prompt_version_is_redone(tmp_path):
    make_images(tmp_path / "in", 3)
    cfg = cfg_for(tmp_path)
    run_pipeline(cfg, client=MockClient())
    store = Store(cfg.output_dir)
    rec = store.load_page("scan_001")
    rec["prompt_version"] = "v0"
    store._write_atomic(store.pages / "scan_001.json", json.dumps(rec))
    c = MockClient()
    run_pipeline(cfg, client=c)
    assert c.calls == 1                      # only the stale page


def test_quota_failures_stop_run_and_are_not_counted(tmp_path):
    make_images(tmp_path / "in", 10)
    cfg = cfg_for(tmp_path, workers=1, max_attempts=2, quota_stop_after=3)

    class AlwaysLimited:
        def generate(self, *a, **k):
            raise RateLimited("429")
    res = run_pipeline(cfg, client=AlwaysLimited())
    store = Store(cfg.output_dir)
    assert res["aborted"] and "quota" in res["aborted"]
    assert all(store.total_attempts(f"scan_{i:03d}") == 0 for i in range(1, 11))


def test_table_cell_cleanup_and_noise_note():
    ex = _ex(tables=[{"kind": "price_list", "columns": ["a", "b", "c"], "rows": [
        ["1.", "Same, in case..", "150.00"],
        ["2.", "per set", "per set\n 4.50"],
        ["3.", "Geissler Tubes.\n     Size\n     Length\n     Each\n     Sml.", ""]]}])
    out, notes = normalize(ex)
    rows = out.tables[0].rows
    assert rows[0][1] == "Same, in case"
    assert rows[1][2] == "per set 4.50"
    assert any(n.startswith("cell_layout_noise") for n in notes)
    assert any(n.startswith("dot_leader_stripped") for n in notes)


def test_spaced_caps_heading_becomes_running_header():
    ex = _ex(blocks=[{"type": "heading", "text": "B U T T E R"},
                     {"type": "heading", "text": "A real heading"}])
    out, _ = normalize(ex)
    assert [b.type for b in out.blocks] == ["running_header", "heading"]


def test_only_option_limits_processing(tmp_path):
    make_images(tmp_path / "in", 5)
    cfg = cfg_for(tmp_path)
    c = MockClient()
    run_pipeline(cfg, client=c, only={"scan_002", "scan_004"})
    assert c.calls == 2


def test_slash_fractions_become_unicode():
    ex = _ex(blocks=[{"type": "paragraph", "text": "chamber 6 1/2x2 in., 43 1/2 in., 20 1/4 in., one of 1/2 kilo, 3/16 stays, 6 \u00bd"}])
    out, notes = normalize(ex)
    assert out.blocks[0].text == "chamber 6\u00bdx2 in., 43\u00bd in., 20\u00bc in., one of \u00bd kilo, 3/16 stays, 6\u00bd"


def test_renormalize_updates_saved_pages_without_model_calls(tmp_path):
    from pipeline.renormalize import renormalize_all
    make_images(tmp_path / "in", 2)
    cfg = cfg_for(tmp_path)
    run_pipeline(cfg, client=MockClient())
    store = Store(cfg.output_dir)
    rec = store.load_page("scan_001")
    rec["blocks"].append({"type": "paragraph", "text": "load of 5 1/2 kilo"})
    store._write_atomic(store.pages / "scan_001.json", json.dumps(rec))
    assert renormalize_all(cfg) == 1
    assert store.load_page("scan_001")["blocks"][-1]["text"] == "load of 5\u00bd kilo"
    assert renormalize_all(cfg) == 0                   # running it again changes nothing
