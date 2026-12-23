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

## The label audit

Two samples of test receipts were compared with the photo, one field at a time. This was one pass, and no human annotator has confirmed the corrections yet, so treat the audited scores as provisional.

1. **A random sample**, 40 test receipts drawn with seed 2021, all five fields of each (200 fields). It estimates how often the annotation itself is wrong, without regard to any system. 32 fields (16%, 95% interval 9–24% by bootstrap over receipts) are wrong or not annotated although printed; 18 of the 40 receipts have at least one. Counting small typos as well, 22%.
2. **Agreement disputes**, every test field where the two strongest systems (vision extraction with gpt-6-luna, and GLM-OCR text with gpt-6-luna) give the same answer and both disagree with the annotation: 76 fields on 64 receipts. On the 55 of those receipts not already in the random sample (65 fields), the annotation was wrong in 48 fields and right in 4, and 13 fields have two defensible readings.

`label_fixes.jsonl` holds one line per decision: `original`, `corrected`, the verdict and the reason, and `found_by` (`random` or `consensus`). Verdicts:

| Verdict | Meaning | Count |
|---|---|---:|
| `wrong` | the annotated text or number differs from the print (e.g. 408,000 for a printed 106.000đ; a date read as 2028) | 59 |
| `missing` | printed and readable but not annotated, or boxed under another field | 21 |
| `minor` | a typo or a caption left in, corrected to the printed text | 13 |
| `parse` | the annotation is right but our ground truth kept one of two printed values | 6 |
| `ambiguous` | two readings are both defensible (a brand line and a store line, a subtotal and the amount paid) | 11 |

When `corrected` is a list, any of its values is accepted (`vndoc.score.field_scores` scores against the closest). This covers receipts that print an entry and an exit time, `09:36 CH` (PM) written either way, and sellers whose annotation joins a logo line to the store name.

Recurring annotation errors: a seller box holding only the last word of a two-line name (`PHẢ`, transcribed `VHA`) on nine receipts of one shop; `MINIMART ANANAN`; `VM Commerce`; day and month swapped; a time read from the date; a total with one wrong digit.

**Bias.** The second sample was chosen by two systems, so its corrections favour them: rescoring the full test set on all fixes inflates their gain. The fair comparison is on the 40 random receipts, where every field was checked whatever the systems said; the systems' answers were shown to the checker next to the crop, which may still pull a decision toward them. `python -m vndoc.rescore` prints both label sets.

| System | 40 random receipts, original labels | same receipts, audited |
|---|---:|---:|
| baseline-crnn | .677 (.57–.77) | .635 (.51–.74) |
| baseline-vietocr | .716 (.61–.80) | .685 (.57–.79) |
| glm-ocr-kie | .671 (.58–.75) | .685 (.60–.76) |
| senocr-vi+luna | .645 (.55–.73) | .691 (.59–.79) |
| paddleocr-vl-1.6+luna | .710 (.62–.80) | .736 (.64–.83) |
| glm-ocr+luna | .806 (.73–.87) | .876 (.82–.93) |
| gpt-6-luna-p3 (vision) | .845 (.77–.91) | .888 (.82–.95) |

Field accuracy, 95% interval by bootstrap over receipts; 155 scored fields on the original labels, 178 on the audited ones (the added fields were printed but not annotated).

**Agreement as a review signal.** On the 40 audited random receipts the vision and GLM-OCR systems agree on 81% of fields, and 99.3% of those agreed fields are right; where they disagree the vision answer is right 42% of the time. Sending only disagreements to a person keeps four of five fields automatic. The models' own confidence numbers do not separate right from wrong answers and are not used.
