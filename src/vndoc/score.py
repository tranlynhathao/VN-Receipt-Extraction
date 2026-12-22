"""Field scores for one system on one split, with bootstrap intervals.

A field is scored only on receipts whose ground truth has it. A prediction of null there counts as
wrong (a miss). Text fields (seller, address) are compared after folding case, diacritics and
punctuation; `exact` needs the folded strings to be equal, `anls` is 1 - normalised edit distance,
set to 0 when the distance is above 0.5 (the ANLS rule of DocVQA). Date, time and total are exact.
"""

from __future__ import annotations

import random

from rapidfuzz.distance import Levenshtein

from vndoc import normalize as N

TEXT_FIELDS = ("seller", "address")


def field_scores(field: str, gt, pred) -> dict:
    """`gt` may be a list of accepted readings (an audited field printed twice, such as the
    entry and exit time); the prediction is scored against the closest one."""
    if isinstance(gt, list):
        return max((field_scores(field, g, pred) for g in gt), key=lambda s: (s["anls"], s["exact"]))
    if field in TEXT_FIELDS:
        a, b = N.fold(gt), N.fold(pred)
        if not b:
            return {"exact": 0.0, "anls": 0.0}
        nld = Levenshtein.normalized_distance(a, b)
        return {"exact": float(a == b), "anls": 0.0 if nld > 0.5 else 1.0 - nld}
    ok = float(pred is not None and pred == gt)
    return {"exact": ok, "anls": ok}


def correct(field: str, gt, pred, text_threshold: float = 0.9) -> bool:
    """The yes/no used for receipt-level accuracy and for routing: text fields within 10% edits."""
    return field_scores(field, gt, pred)["anls"] >= (text_threshold if field in TEXT_FIELDS else 1.0)


def per_item(gts: dict[str, dict], preds: dict[str, dict]) -> list[dict]:
    """One row per (receipt, field) that has ground truth."""
    rows = []
    for rid, gt in gts.items():
        p = preds.get(rid, {})
        conf = p.get("confidence", {})
        for f in N.FIELDS:
            if gt.get(f) is None:
                continue
            s = field_scores(f, gt[f], p.get(f))
            rows.append(
                {
                    "id": rid,
                    "field": f,
                    **s,
                    "correct": correct(f, gt[f], p.get(f)),
                    "answered": p.get(f) is not None,
                    "confidence": float(conf.get(f, 0.0)),
                }
            )
    return rows


def _mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def bootstrap(rows: list[dict], stat, n: int = 1000, seed: int = 0) -> tuple[float, float]:
    """95% interval, resampling receipts (not fields) so a receipt's fields stay together."""
    ids = sorted({r["id"] for r in rows})
    by = {i: [r for r in rows if r["id"] == i] for i in ids}
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        sample = [r for i in rng.choices(ids, k=len(ids)) for r in by[i]]
        vals.append(stat(sample))
    vals.sort()
    return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def risk_coverage(rows: list[dict], target: float = 0.98) -> dict:
    """Accept a field automatically when confidence >= t; the rest goes to a person.
    Returns the largest share accepted whose accuracy is still >= target."""
    best = {"threshold": None, "coverage": 0.0, "accuracy": None}
    for t in sorted({r["confidence"] for r in rows}, reverse=True):
        acc_rows = [r for r in rows if r["confidence"] >= t]
        acc = _mean(r["correct"] for r in acc_rows)
        cov = len(acc_rows) / len(rows)
        if acc >= target and cov > best["coverage"]:
            best = {"threshold": t, "coverage": cov, "accuracy": acc}
    return best


def summary(gts: dict[str, dict], preds: dict[str, dict]) -> dict:
    rows = per_item(gts, preds)
    out: dict = {"receipts": len(gts), "fields": {}}
    for f in N.FIELDS:
        fr = [r for r in rows if r["field"] == f]
        if not fr:
            continue
        out["fields"][f] = {
            "n": len(fr),
            "exact": _mean(r["exact"] for r in fr),
            "anls": _mean(r["anls"] for r in fr),
            "correct": _mean(r["correct"] for r in fr),
            "answered": _mean(r["answered"] for r in fr),
            "correct_ci95": bootstrap(fr, lambda s: _mean(r["correct"] for r in s)),
        }
    all_ok = {}
    for r in rows:
        all_ok[r["id"]] = all_ok.get(r["id"], True) and r["correct"]
    out["field_accuracy"] = _mean(r["correct"] for r in rows)
    out["field_accuracy_ci95"] = bootstrap(rows, lambda s: _mean(r["correct"] for r in s))
    out["receipt_accuracy"] = _mean(all_ok.values())
    out["wrong_but_sure"] = _mean(r["confidence"] >= 0.9 and r["answered"] and not r["correct"] for r in rows)
    out["auto_at_98"] = risk_coverage(rows, 0.98)
    return out
