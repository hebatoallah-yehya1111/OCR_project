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
    for _ in range(3):
        run_pipeline(cfg, client=MockClient(fail_rate=1.0))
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
