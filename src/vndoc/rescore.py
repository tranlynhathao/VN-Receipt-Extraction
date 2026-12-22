"""Score saved predictions again, on the original and on the audited labels, without reading any image.

    python -m vndoc.rescore --gt gt.jsonl --reports reports --systems a,b --fixes eval/label_fixes.jsonl

For each system it reads `<reports>/<system>.preds.json` (written by `vndoc.run --preds`), takes cost
and latency from `<system>.orig.json`, and writes `<system>.audited.json` beside them. The table it
prints has one row per system and split: field and receipt accuracy on both label sets.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vndoc.audit import apply_fixes
from vndoc.run import load_gt
from vndoc.score import summary


def rescore(gts: dict, preds: dict, splits: dict, names: list[str]) -> dict:
    return {n: summary({r: gts[r] for r in splits[n] if r in preds}, preds) for n in names}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--reports", type=Path, required=True)
    ap.add_argument("--systems", required=True)
    ap.add_argument("--fixes", type=Path, default=Path("eval/label_fixes.jsonl"))
    ap.add_argument("--splits", type=Path, default=Path("eval/splits.json"))
    ap.add_argument("--split", default="test_seen,test_unseen")
    a = ap.parse_args()

    orig = load_gt(a.gt)
    audited = apply_fixes(orig, a.fixes)
    splits = json.loads(a.splits.read_text(encoding="utf-8"))
    names = a.split.split(",")
    print(f"{'system':24} {'split':12} {'field orig':>10} {'field aud':>10} {'receipt orig':>12} {'receipt aud':>12}")
    for system in a.systems.split(","):
        preds = json.loads((a.reports / f"{system}.preds.json").read_text(encoding="utf-8"))
        before, after = rescore(orig, preds, splits, names), rescore(audited, preds, splits, names)
        meta = json.loads((a.reports / f"{system}.orig.json").read_text(encoding="utf-8"))
        for n in names:
            for k in ("cost_usd_per_receipt", "latency_s_median", "missing"):
                if k in meta["splits"].get(n, {}):
                    after[n][k] = meta["splits"][n][k]
            b, c = before[n], after[n]
            print(
                f"{system:24} {n:12} {b['field_accuracy']:10.3f} {c['field_accuracy']:10.3f}"
                f" {b['receipt_accuracy']:12.3f} {c['receipt_accuracy']:12.3f}"
            )
        report = {**{k: meta[k] for k in ("system", "source", "model")}, "labels": str(a.fixes), "splits": after}
        (a.reports / f"{system}.audited.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
