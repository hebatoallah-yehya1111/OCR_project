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

## Version 2 changes (after checking the first 6 real pages against the images)
- Prompt v2: long s is written as plain "s", no LaTeX fractions, page number only in
  `printed_page_number`, dictionary guide words are `running_header`, printer's signatures
  (e.g. "D d 2") are `signature` and not `catchword`, fixed price-list column names.
- `normalize.py` fixes the same things in code after the model answers and logs each change in
  `normalizations` (long s kept by the model as ſ, LaTeX fractions, duplicated page number,
  signature typed as catchword, price column names).
- New check `suspect_f_for_s`: flags pages where the long s was probably read as f.
- A page made with an older prompt version is redone automatically on the next run.
  Copy `out/` somewhere first if you want to compare old and new results.
- Rate-limit-only failures no longer use up a page's attempts; after `quota_stop_after`
  such pages in a row the run stops and tells you to wait.
- Each page record keeps `retry_log` (why earlier attempts failed).

## Known limits of the checks
- `quality: ok` means the structure passes the checks, not that the text is correct.
  In the first 6 pages, wrong text and wrong block types appeared on pages marked ok.
- A wrong catchword (for example reading the signature instead of the real catchword)
  is only partly repaired: the type is corrected, but a missing real catchword is not found.

## Not done / not verified
- Not yet run against the real API or the full 300 pages.
- Blank-page shortcut is off until calibrated (`python run.py scores`).
- Labels in `train.jsonl` are model output, not human-checked, except pages you check yourself.
