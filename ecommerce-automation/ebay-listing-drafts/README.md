# Product Photos -> eBay Listing Drafts (demo)

Takes product photos, uses a **vision LLM** to read brand / model / colour / material from the photo, drafts an eBay-style
title (<= 80 chars), description and item specifics as **JSON**, removes duplicate uploads, validates the result with
deterministic rules, and puts everything in a **human-approval queue**. Nothing is posted to eBay.

> **Demo disclaimer.** The 5 photos in `sample_photos/` are **AI-generated sample images of fictional brands**
> (AURALIS, TERRAVALE, KRONOS, VELOX, LUMIERA), not real inventory. `headphones_duplicate_upload.jpg` is a resized/recompressed
> copy of the headphones photo, used to test duplicate detection. The approvals in the screenshot were made by the author
> with `approve.py` (reviewer name `demo-reviewer`) to demonstrate the workflow.

![Human-approval queue of eBay listing drafts](screenshots/01-listing-queue.png)

![Vision extraction, duplicate detection, and the approval audit log](screenshots/02-validation-audit.png)

## What was actually run
* Model: **Qwen2.5-VL-3B-Instruct (Q4_K_M) + mmproj Q8_0** locally with **llama.cpp `llama-server` (b13028)**, CPU only.
  Two calls per photo (vision extraction, then text drafting), ~10-25 s per photo in total, temperature 0, seed 7.
  Any OpenAI-compatible vision endpoint works via `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` (other models not tested here).
* Result of the real run: 6 uploads -> 1 duplicate skipped -> 5 drafts. 2 passed validation, 3 were flagged
  (unverifiable feature claims such as "wireless" / "noise cancelling" / "digital", and one OCR slip, "TERRARVALE" for "TERRAVALE").
  A human then fixed/approved 4 and left the camera in the queue as `needs_edit`. This is the kind of error the approval step is for.

## Pipeline
1. **Dedupe images** - perceptual hash (dHash), Hamming distance <= 10 -> skipped and logged.
2. **Vision extraction** - JSON-schema constrained (`product_type, brand, model, color, material, visible_text, notable_features, confidence`).
3. **Draft listing** - title + description from the extracted facts only. Item specifics are built **by code** from a whitelist of keys, not by the LLM.
4. **Validation** - title length, brand in title, shouting, price/condition/shipping/warranty claims, feature claims not visible in the photo,
   model field that looks like a sentence, duplicate brand+model.
5. **Human approval** - `approve.py list|approve|edit|reject|export`; approving a flagged item needs `edit` or `--override "reason"`;
   every decision is appended to `output/approvals_log.jsonl`. `export` writes only approved items to CSV/JSON.

Price, condition, quantity and shipping profile are **never invented** - `seller_must_provide` stays `null` for the seller.

## Files
`listing_pipeline.py`, `approve.py`, `sample_photos/`, `output/listings/*.json` (one per item), `output/run_log.jsonl` (raw model outputs),
`output/approved/approved_listings.{json,csv}`, `render_report.py`, `screenshots/*.png`.

## Run it
```bash
pip install requests pillow
# vision server, e.g.: llama-server -m Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf --mmproj mmproj-Qwen2.5-VL-3B-Instruct-Q8_0.gguf --port 8082 --alias qwen2.5-vl-3b-instruct
python listing_pipeline.py && python approve.py list
```
