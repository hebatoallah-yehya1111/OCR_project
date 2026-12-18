"""One command for the whole folder:  python run.py
Resumes from out/ if it was stopped. Sub-commands: scores, status."""
import argparse
import logging
import sys
from pathlib import Path

from pipeline.config import load_config
from pipeline.errors import Fatal
from pipeline.export import export_all
from pipeline.preprocess import prepare_image
from pipeline.renormalize import renormalize_all
from pipeline.report import summarize
from pipeline.runner import list_pages, run_pipeline

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def setup_logging(out_dir: str):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    fmt = "%(asctime)s %(levelname)s %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=[
        logging.StreamHandler(), logging.FileHandler(Path(out_dir) / "run.log", encoding="utf-8")])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="?", default="run", choices=["run", "scores", "status", "renormalize"])
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--input")
    ap.add_argument("--out")
    ap.add_argument("--provider")
    ap.add_argument("--limit", type=int, help="only the first N pages (for trials)")
    ap.add_argument("--only", help="comma separated page ids to (re)process, e.g. scan_001,scan_004")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    cfg.input_dir = args.input or cfg.input_dir
    cfg.output_dir = args.out or cfg.output_dir
    cfg.provider = args.provider or cfg.provider
    setup_logging(cfg.output_dir)
    pages = list_pages(cfg.input_dir)                 # export and summary always cover every page
    only = {x.strip() for x in args.only.split(",")} if args.only else None

    if args.command == "scores":      # use this to calibrate the blank-page threshold
        for p in pages:
            print(p.name, round(prepare_image(p).ink_score, 5))
        return 0

    if args.command == "renormalize":
        logging.info("pages changed: %d", renormalize_all(cfg))
        logging.info("exported: %s", export_all(cfg, pages))
        print(summarize(cfg, [p.stem for p in pages]))
        return 0

    if args.command == "run":
        try:
            result = run_pipeline(cfg, limit=args.limit, only=only)
            print(result)
        except Fatal as exc:
            logging.error("Cannot start: %s", exc)
            return 2
        if result["aborted"]:
            logging.error("Run stopped early: %s", result["aborted"])
        if result["gave_up"]:
            logging.warning("Gave up on %d pages (too many attempts): %s",
                            len(result["gave_up"]), ", ".join(result["gave_up"]))
        logging.info("exported: %s", export_all(cfg, pages))

    print(summarize(cfg, [p.stem for p in pages]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
