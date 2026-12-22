"""Run a system over a split, cache each answer, stop at a spending cap, then score.

--source image             a vision LLM reads the image (paid);
--source text:FILE.jsonl   a text LLM extracts the fields from another model's OCR text (paid);
--source fields:FILE.jsonl the fields are already extracted (GLM-OCR's JSON mode, the baseline): free.

Answers are cached per image, so a rerun only pays for images not read yet. Every paid call is
appended to a spend ledger shared by all runs, and the run stops before the ledger passes --budget.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from vndoc.audit import apply_fixes
from vndoc.schema import Extraction
from vndoc.score import summary
from vndoc.vlm import Config, Reader


def from_fields(rec: dict) -> dict:
    """A record with ready fields: the baseline's {"fields": ...} or GLM-OCR's JSON text."""
    fields = rec.get("fields")
    if fields is None:
        text = rec.get("text", "").strip().removeprefix("```json").removesuffix("```").strip()
        try:
            fields = json.loads(text)
        except json.JSONDecodeError:
            fields = {}
    conf = rec.get("confidence", {})
    data = {
        k: {"value": None if fields.get(k) in (None, "") else str(fields.get(k)), "confidence": conf.get(k, 0.0)}
        for k in ("seller", "address", "date", "time", "total")
    }
    if "timestamp" in fields:  # the baseline reads date and time as one box
        data["date"] = data["time"] = {"value": fields["timestamp"] or None, "confidence": conf.get("timestamp", 0.0)}
    return Extraction.model_validate(data).normalised()


def load_gt(path: Path) -> dict[str, dict]:
    with open(path, encoding="utf-8") as f:
        return {g["id"]: g for g in map(json.loads, f)}


def spent(ledger: Path) -> float:
    if not ledger.exists():
        return 0.0
    with open(ledger, encoding="utf-8") as f:
        return sum(json.loads(line)["cost_usd"] for line in f if line.strip())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--images", type=Path)
    ap.add_argument("--source", default="image", help="image, text:FILE.jsonl or fields:FILE.jsonl")
    ap.add_argument("--splits", type=Path, default=Path("eval/splits.json"))
    ap.add_argument("--split", default="test_seen,test_unseen", help="comma-separated split names")
    ap.add_argument("--system", required=True, help="name of the run folder, e.g. the model name")
    ap.add_argument("--runs", type=Path, required=True, help="folder for cached answers and the spend ledger")
    ap.add_argument("--limit", type=int, default=0, help="read at most this many images of each split")
    ap.add_argument("--budget", type=float, default=0.0, help="cap in USD for the whole ledger")
    ap.add_argument("--report", type=Path, help="write the scores here as JSON")
    ap.add_argument("--preds", type=Path, help="write the normalised predictions here as JSON")
    ap.add_argument("--fixes", type=Path, help="score on the audited labels (eval/label_fixes.jsonl)")
    a = ap.parse_args()

    gts = load_gt(a.gt)
    if a.fixes:
        gts = apply_fixes(gts, a.fixes)
    all_preds: dict[str, dict] = {}
    splits = json.loads(a.splits.read_text(encoding="utf-8"))
    cache = a.runs / a.system
    cache.mkdir(parents=True, exist_ok=True)
    ledger = a.runs / "spend.jsonl"
    kind, _, path = a.source.partition(":")
    records = {}
    if path:
        with open(path, encoding="utf-8") as f:
            records = {r["id"]: r for r in map(json.loads, f) if r}
    reader = Reader(Config()) if kind in ("image", "text") else None
    report = {
        "system": a.system,
        "source": a.source,
        "model": reader.config.model_name if reader else None,
        "splits": {},
    }

    for name in a.split.split(","):
        ids = splits[name][: a.limit] if a.limit else splits[name]
        preds, costs, lat = {}, [], []
        missing = [r for r in ids if kind == "text" and r not in records]
        if missing:  # the OCR job has not read these yet: score only the rest, and say so
            print(f"{name}: {len(missing)} receipts have no OCR output and are left out")
            ids = [r for r in ids if r not in missing]
        for i, rid in enumerate(ids, 1):
            if kind == "fields":
                rec = records.get(rid, {})
                preds[rid] = from_fields(rec)
                costs.append(0.0)
                lat.append(rec.get("seconds", 0.0))
                continue
            out = cache / (rid + ".json")
            if not out.exists():
                if spent(ledger) >= a.budget:
                    raise SystemExit(f"budget of ${a.budget:.2f} reached; {len(preds)} of {len(ids)} read")
                if kind == "image":
                    res = reader.read(a.images / rid)
                else:
                    res = reader.read_text(records[rid]["text"])
                    res["ocr_seconds"] = records[rid].get("seconds", 0.0)
                out.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
                with open(ledger, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"system": a.system, "id": rid, "cost_usd": res["cost_usd"]}) + "\n")
                print(f"{name} {i}/{len(ids)} ${res['cost_usd']:.5f} {res['latency_s']:.1f}s", flush=True)
            res = json.loads(out.read_text(encoding="utf-8"))
            preds[rid] = res["pred"]
            costs.append(res["cost_usd"])
            ocr_s = records[rid].get("seconds", 0.0) if kind == "text" else 0.0  # the OCR run being scored
            lat.append(res["latency_s"] + ocr_s)
        all_preds.update(preds)
        s = summary({r: gts[r] for r in ids}, preds)
        s["cost_usd_per_receipt"] = sum(costs) / len(costs)
        s["latency_s_median"] = sorted(lat)[len(lat) // 2]
        s["missing"] = len(missing)
        report["splits"][name] = s
        print(f"{name}: field accuracy {s['field_accuracy']:.3f}, receipt {s['receipt_accuracy']:.3f}")
    print(f"ledger total ${spent(ledger):.4f}")
    if a.preds:
        a.preds.parent.mkdir(parents=True, exist_ok=True)
        a.preds.write_text(json.dumps(all_preds, ensure_ascii=False), encoding="utf-8")
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
