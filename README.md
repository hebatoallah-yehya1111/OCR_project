# Page-to-structured-data pipeline

Turns page photos into `pages.jsonl` (structured records) and `train.jsonl` (fine-tuning file).

## Run (one command)
```
pip install -r requirements.txt
cp .env.example .env            # put your key in .env
python list_models.py           # copy a vision-capable model name into config.yaml
# unzip the images into ./scans
python run.py                   # run + export + summary
```
- Stopped or crashed? Run the same command again. Finished pages are skipped.
- Try a few pages first: `python run.py --limit 10`
- Check progress: `python run.py status`
- Offline test of the reliability logic (no key needed): `pytest`

## What it does
- One JSON file per page in `out/pages/`, written atomically.
- Failed pages go to `out/failed/` and are retried on the next run, up to `max_total_attempts`.
- Handles: rate limits (long backoff + global requests-per-minute cap), timeouts,
  server errors, malformed JSON (one repair try that shows the model its own error;
  bad output is saved in `out/raw_bad_output/`).
- A wrong key or wrong model name stops the run at once instead of failing 300 pages.
- Every page gets `quality_flags`; pages with serious flags get `quality: review` and
  are left out of `train.jsonl`. `pages.jsonl` always has all pages, with honest status.
- Tokens are recorded per page; `out/summary.json` has totals and a cost estimate if
  prices are set in `config.yaml`.

## Not done / not verified
- Not yet run against the real API or the full 300 pages.
- Blank-page shortcut is off until calibrated (`python run.py scores`).
- Labels in `train.jsonl` are model output, not human-checked, except pages you check yourself.
