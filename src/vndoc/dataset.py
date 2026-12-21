"""MC-OCR 2021 receipts: ground truth per field and a store-aware split.

The annotation CSV (`mcocr_train_df.csv`) has, per image, the text boxes of four fields. A field can
span several boxes (an address over three lines) and the boxes include printed captions such as
"Tổng tiền:". `ground_truth` joins and normalises them; a field with no box, or a total with no
number in it, is None and is left out of that field's score.
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

from rapidfuzz import fuzz

from vndoc import normalize as N

LABELS = {"SELLER": "seller", "ADDRESS": "address", "TIMESTAMP": "timestamp", "TOTAL_COST": "total"}


def read_rows(csv_path: Path) -> list[dict]:
    csv.field_size_limit(10**8)
    with open(csv_path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def boxes(row: dict) -> list[dict]:
    """The annotated boxes in reading order: label, text and [x, y, w, h] in image pixels."""
    texts = row["anno_texts"].split("|||") if row["anno_texts"] else []
    labels = row["anno_labels"].split("|||") if row["anno_labels"] else []
    polys = ast.literal_eval(row["anno_polygons"]) if row["anno_polygons"] else []
    out = []
    for i, (t, lab) in enumerate(zip(texts, labels, strict=False)):
        lab = "TOTAL_COST" if lab == "TOTAL_TOTAL_COST" else lab
        if lab not in LABELS:
            continue
        bbox = polys[i]["bbox"] if i < len(polys) else None
        out.append({"label": LABELS[lab], "text": N.clean_text(t), "bbox": bbox})
    return out


def plausible_total(v: int | None) -> int | None:
    """Below 1,000 đồng the annotated total is a mislabelled box (a counter number, a tail)."""
    return v if v is not None and v >= 1000 else None


def ground_truth(row: dict) -> dict:
    parts: dict[str, list[str]] = defaultdict(list)
    for b in boxes(row):
        parts[b["label"]].append(b["text"])
    stamp = " ".join(parts["timestamp"])
    seller = N.seller(" ".join(parts["seller"])) or None
    address = N.address(", ".join(parts["address"])) or None
    return {
        "id": row["img_id"],
        "seller": seller,
        "address": address,
        "date": N.date(stamp),
        "time": N.time(stamp),
        "total": plausible_total(N.amount(" ".join(parts["total"]))),
        "quality": float(row["anno_image_quality"]),
        "boxes": boxes(row),
    }


def store_key(gt: dict) -> str:
    """A name for the shop, used to keep a shop's receipts on one side of the split."""
    if name := N.fold(gt["seller"]):
        return name
    if place := N.fold(gt["address"])[:24]:
        return "addr:" + place
    return "img:" + gt["id"]


def group_stores(gts: list[dict], threshold: int = 85) -> dict[str, list[str]]:
    """Merge store keys that differ only by OCR-like typos (PHỐ MỎ / PHÓ MỎ, HQUSE / HOUSE)."""
    groups: dict[str, list[str]] = {}
    for gt in sorted(gts, key=lambda g: g["id"]):
        key = store_key(gt)
        match = next((k for k in groups if fuzz.ratio(k, key) >= threshold), None)
        groups.setdefault(match or key, []).append(gt["id"])
    return groups


def split(gts: list[dict], seed: int = 2021, unseen: int = 150, seen: int = 150, val: int = 100) -> dict:
    """test_unseen: whole shops never seen in training. test_seen and val: other receipts of
    shops that stay in training. Big chains stay in training so the unseen set is many shops."""
    rng = random.Random(seed)
    usable = [g for g in gts if g["boxes"]]
    groups = group_stores(usable)
    names = sorted(groups)
    rng.shuffle(names)
    test_unseen: list[str] = []
    for name in names:
        if len(groups[name]) <= 15 and len(test_unseen) + len(groups[name]) <= unseen:
            test_unseen += groups[name]
    rest = sorted({g["id"] for g in usable} - set(test_unseen))
    rng.shuffle(rest)
    return {
        "seed": seed,
        "test_unseen": sorted(test_unseen),
        "test_seen": sorted(rest[:seen]),
        "val": sorted(rest[seen : seen + val]),
        "train": sorted(rest[seen + val :]),
        "stores": {k: len(v) for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", type=Path, required=True, help="mcocr_train_df.csv")
    ap.add_argument("--gt", type=Path, required=True, help="where to write gt.jsonl")
    ap.add_argument("--splits", type=Path, default=Path("eval/splits.json"))
    ap.add_argument("--resplit", action="store_true", help="replace an existing split (it is frozen otherwise)")
    a = ap.parse_args()
    gts = [ground_truth(r) for r in read_rows(a.csv)]
    a.gt.parent.mkdir(parents=True, exist_ok=True)
    with open(a.gt, "w", encoding="utf-8") as f:
        for g in gts:
            f.write(json.dumps(g, ensure_ascii=False) + "\n")
    if a.splits.exists() and not a.resplit:
        s = json.loads(a.splits.read_text(encoding="utf-8"))
    else:
        s = split(gts)
        a.splits.parent.mkdir(parents=True, exist_ok=True)
        a.splits.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sizes = {k: len(v) for k, v in s.items() if isinstance(v, list)}
    print(f"{len(gts)} receipts, {len(s['stores'])} shops, split {sizes}")


if __name__ == "__main__":
    main()
