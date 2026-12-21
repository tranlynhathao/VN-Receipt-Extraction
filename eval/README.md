# Evaluation data

`splits.json` fixes which MC-OCR 2021 receipts each system is scored on. It lists image ids only; the images and annotations are not redistributed here (no licence is stated for them). `python -m vndoc.dataset` rebuilds the ground truth from the annotation file `mcocr_train_df.csv` and refuses to change this split unless asked with `--resplit`.

| Split | Receipts | Use |
|---|---:|---|
| `train` | 753 | training the detector and recogniser of the baseline |
| `val` | 100 | choosing prompts and settings |
| `test_seen` | 150 | other receipts of shops that appear in training |
| `test_unseen` | 150 | shops that never appear in training or validation |

Shops are grouped by their normalised name (or address when the name is not annotated); names within a small edit distance are one shop. Two chains, VinCommerce and Minimart Anan, are half of the data, so `test_unseen` is made of many small shops, which is harder.

## The annotation and its noise

The annotators boxed the four fields, often together with their printed captions ("Tổng tiền:", "Ngày bán:"). `vndoc.normalize` removes the captions and turns dates, times and amounts into one form for the annotation and for every system alike. A field that is not annotated is not scored. A total under 1,000 đồng is treated as not annotated (it is a counter number or a fragment).

Some annotations are wrong: a total that differs from the printed one, a seller box holding one word of the name, an address boxed with the shop name. Scores are reported on the original annotation and on an audited copy; see `label_fixes.jsonl` and the audit procedure in `vndoc.audit`.
