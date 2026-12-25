# VN Receipt Extraction

Read the seller, address, date, time and total from a photo of a Vietnamese retail receipt, and show where each value is printed. Seven ways of doing it are compared on MC-OCR 2021: a two-stage OCR pipeline trained here (YOLO11 field detector, then CRNN or VietOCR), three open OCR models followed by an LLM, and a vision LLM reading the photo directly. All of them are scored on the same normalised fields, on a test set split by store and with its labels checked by eye.

**Live demo:** <https://tranlynhathao.github.io/VN-Receipt-Extraction/> (interface in Vietnamese; two invented sample receipts are provided)

<img src="docs/img/demo.png" alt="The demo page. On the left, a photo of a café receipt with the shop name, address, time, date and total outlined, each in its own colour. On the right, the five values in the same colours, each beside the strip of the photo it was read from and marked as matching the printed line. Below them, a table of all receipts with date, time, total and check, adding up to 335.500 đồng, with buttons to copy it or download it as CSV." width="100%">

## Results

The fairest comparison is on 40 test receipts drawn at random, whose labels were all compared with the photo (field accuracy, 95% bootstrap interval by receipt):

| System | Original labels | Audited labels |
|---|---:|---:|
| Two-stage pipeline: YOLO11s + CRNN | .677 (.57–.77) | .635 (.51–.74) |
| Two-stage pipeline: YOLO11s + VietOCR | .716 (.61–.80) | .685 (.57–.79) |
| GLM-OCR, key-information prompt | .671 (.58–.75) | .685 (.60–.76) |
| SenOCR-Vi text, then gpt-6-luna | .645 (.55–.73) | .691 (.59–.79) |
| PaddleOCR-VL 1.6 text, then gpt-6-luna | .710 (.62–.80) | .736 (.64–.83) |
| GLM-OCR text, then gpt-6-luna | .806 (.73–.87) | .876 (.82–.93) |
| **gpt-6-luna reading the photo** (the demo) | .845 (.77–.91) | **.888 (.82–.95)** |

On the whole test set, 150 receipts from stores seen in training and 150 from stores never seen:

| System | Seen, original | Seen, audited | Unseen, original | Unseen, audited | Unseen receipts fully right | Cost per receipt (USD) | Median seconds per receipt |
|---|---:|---:|---:|---:|---:|---:|---:|
| YOLO11s + CRNN | .844 | .864 | .392 | .402 | .090 | 0 | 0.07 (T4) |
| YOLO11s + VietOCR | .825 | .844 | .495 | .510 | .228 | 0 | 1.5 (T4) |
| GLM-OCR, key-information prompt | .772 | .789 | .668 | .722 | .400 | 0 | 5.4 (T4) |
| SenOCR-Vi + gpt-6-luna | .741 | .766 | .630 | .699 | .421 | 0.00012 | 11.1 (T4 + API) |
| PaddleOCR-VL 1.6 + gpt-6-luna | .808 | .835 | .640 | .716 | .441 | 0.00012 | 11.1 (T4 + API) |
| GLM-OCR + gpt-6-luna | .884 | .919 | .759 | .855 | .634 | 0.00013 | 13.8 (T4 + API) |
| gpt-6-luna reading the photo | .925 | .957 | .748 | .840 | .593 | 0.00022 | 1.8 (API) |

What the numbers say:

- The two-stage pipeline learns the layouts of the stores it was trained on and does not transfer: it is near the top on seen stores and last on unseen ones.
- Reading the photo with a vision LLM and reading GLM-OCR's text with the same LLM are level (their intervals overlap everywhere). The vision LLM needs no GPU and is several times faster; the OCR route is cheaper per call but needs a GPU.
- The audited scores on the full test set favour the two best systems: the label disputes were found where they agreed with each other against the label. The 40-receipt table has no such bias. `eval/README.md` gives the details.
- The vision LLM's own confidence is of no use as a filter: on unseen stores, a threshold strict enough to keep 98% of accepted fields right accepts fewer than 2% of them.

Cost and latency are medians over the test set. GPU time on Kaggle is not counted in the cost.

## How the demo works

The page sets each of the five values beside the strip of the photo that shows it, so a reader can compare by eye and correct a value by hand. Several photos can be added at once; every receipt becomes a line of one table, which is copied or saved as CSV. Everything collected stays in the page and is gone when it is closed.

<img src="docs/diagrams/architecture.svg" alt="Architecture. Demo: the visitor's photo goes from a static page on GitHub Pages to an API on Modal, which asks gpt-6-luna for the five values and, at the same time, runs RapidOCR to find the text lines; each value is matched to the line that prints it and comes back with its box. Evaluation: MC-OCR 2021 is split by store, three families of systems read the test receipts, and their answers are normalised and scored against labels corrected by a label audit." width="100%">

1. The page (static, on GitHub Pages) turns the photo upright, shrinks it to at most 2000 pixels and sends it to the API. Opening the page costs nothing; the API on Modal starts on the first request and stops after a minute without one.
2. The API asks gpt-6-luna for the five values in a fixed JSON schema (`src/vndoc/vlm.py`), copying the text as printed.
3. At the same time a small OCR model on the CPU (RapidOCR, PP-OCRv4 in ONNX) finds the text lines and their positions. It reads Vietnamese poorly, but well enough to find a line again.
4. Each value is matched to the line that prints it: names and addresses on text without diacritics, dates, times and amounts on their digits (`src/vndoc/locate.py`). A value with no matching line gets no box and is flagged for checking. On a handful of receipts tried while building the demo, neither the LLM's own coordinates nor the trained YOLO detector placed the boxes reliably on unfamiliar layouts; matching did.
5. Dates, times and amounts are normalised (`src/vndoc/normalize.py`). Nothing is stored. Each visitor has a quota per hour and per day, and there is a cap per day for everyone.

## Evaluation

- **Data:** MC-OCR 2021, the 1,155 annotated training receipts (the official test labels are not public). Each field is the text of its annotated boxes, joined and normalised.
- **Split:** by store, frozen in `eval/splits.json`. Train 753, validation 100 (prompts were tuned only here), test on seen stores 150, test on unseen stores 150.
- **Scoring:** a seller or address is right when its ANLS is at least 0.9; a date, time or total must match exactly after normalisation. Fields with no label are not scored. Intervals are 95% bootstrap intervals over receipts.
- **Label audit:** about one test field in six was found wrong or missing on a random sample. 110 corrections, each with its reason, are in `eval/label_fixes.jsonl`; both label sets are always reported. See `eval/README.md`.

## Reproduce

```bash
uv sync                                             # Python 3.12
uv run pytest -q && uv run ruff check .

# ground truth and the frozen split from MC-OCR's annotation CSV
uv run python -m vndoc.dataset --csv mcocr_train_df.csv --gt data/gt.jsonl

# the vision LLM on the test splits (paid; stops before the spending cap)
LLM_API_KEY=... LLM_MODEL=gpt-6-luna LLM_REASONING_EFFORT=none LLM_PRICE_IN=0.10 LLM_PRICE_OUT=0.50 \
uv run python -m vndoc.run --gt data/gt.jsonl --images data/img --system gpt-6-luna-p3 \
  --runs runs --budget 2 --report reports/gpt-6-luna-p3.orig.json --preds reports/gpt-6-luna-p3.preds.json

# rescore saved predictions on the original and the audited labels
uv run python -m vndoc.rescore --gt data/gt.jsonl --reports reports --systems gpt-6-luna-p3,glm-ocr+luna
```

The GPU jobs ran on Kaggle (T4): `jobs/baseline.py` trains and runs the two-stage pipeline, `jobs/open_ocr.py` runs the open OCR models. Their output is scored with `vndoc.run --source fields:…` or `--source text:…`.

Run the demo locally:

```bash
uv sync --group demo
LLM_API_KEY=... LLM_MODEL=gpt-6-luna LLM_REASONING_EFFORT=none VNDOC_CORS_ORIGINS=http://127.0.0.1:8765 \
uv run uvicorn vndoc.demo:app --port 8077
python -m http.server 8765 --directory web          # web/index.html points at the API in its vndoc-api meta tag
```

Deploy: `modal deploy deploy/modal_app.py`, then `python deploy/build_static.py --api <the Modal URL>` builds the page (`.github/workflows/pages.yml` does this on every push to `main`).

## Limitations

- The labels are noisy even after the audit: only the sampled and disputed fields were checked.
- No human annotator has confirmed the label corrections yet. They were made in one pass, with the systems' answers in view, so the audited scores are provisional; the scores on the original labels do not depend on them.
- The vision LLM sometimes completes an address from what is typical instead of what is printed (a district name changed to a nearby one), and sometimes drops a diacritic in a large heading. A box around the matching line makes such errors visible; it does not prevent them.
- Dates are read day first, as Vietnamese receipts print them; a month-first date is normalised wrongly.
- PaddleOCR-VL drops the right-hand column of some receipts, which costs it totals. VietOCR misreads boxes that are rotated more than a few degrees.
- The demo sends photos to OpenAI. Do not upload a receipt you would not share.

## Licences

Code: Apache 2.0 (`LICENSE`). MC-OCR 2021 images and annotations are not redistributed here; the sample receipts in `web/samples/` are drawn by `deploy/sample_receipts.py` for invented shops. RapidOCR and the PP-OCR models are Apache 2.0. Ultralytics (AGPL-3.0) is installed only inside the Kaggle training job and is not part of this repository. Fonts: Be Vietnam Pro, Sono and Handjet (a static cut), all SIL OFL.
