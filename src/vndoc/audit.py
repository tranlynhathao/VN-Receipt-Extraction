"""Label audit: list the test fields where some system disagrees with the annotation, with a crop.

Each disputed field gets one image: the annotated box enlarged, with the annotation and every
system's answer printed under it. A person (or a reviewer) decides from the image whether the
annotation is right; decisions go to eval/label_fixes.jsonl as
  {"id": ..., "field": ..., "original": ..., "corrected": ..., "reason": ...}
and `apply_fixes` produces the audited ground truth. Fields no system disputes are not reviewed,
which favours the systems used to find disputes; scores on the original labels are always kept.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from vndoc import normalize as N
from vndoc.score import correct

FIELD_LABEL = {"seller": "seller", "address": "address", "date": "timestamp", "time": "timestamp", "total": "total"}


def apply_fixes(gts: dict[str, dict], fixes_path: Path) -> dict[str, dict]:
    """A copy of the ground truth with the audited corrections applied."""
    out = {k: dict(v) for k, v in gts.items()}
    if fixes_path.exists():
        with open(fixes_path, encoding="utf-8") as f:
            for fx in map(json.loads, f):
                if fx["id"] in out:
                    out[fx["id"]][fx["field"]] = fx["corrected"]
    return out


def disputes(gts: dict[str, dict], systems: dict[str, dict[str, dict]]) -> list[dict]:
    """Every field where some system disagrees with the annotation (or answers where it is empty)."""
    rows = []
    for rid, gt in gts.items():
        for f in N.FIELDS:
            answers = {s: p.get(rid, {}).get(f) for s, p in systems.items()}
            wrong = [
                s for s, v in answers.items() if v is not None and gt.get(f) is not None and not correct(f, gt[f], v)
            ]
            extra = gt.get(f) is None and any(v is not None for v in answers.values())
            if wrong or extra:
                rows.append({"id": rid, "field": f, "gt": gt.get(f), "answers": answers})
    return rows


def consensus(gts: dict[str, dict], systems: dict[str, dict[str, dict]], pair: tuple[str, str]) -> list[dict]:
    """Fields where two independent systems give the same answer and the annotation says otherwise."""
    a, b = pair
    rows = []
    for rid, gt in gts.items():
        for f in N.FIELDS:
            va, vb, g = systems[a].get(rid, {}).get(f), systems[b].get(rid, {}).get(f), gt.get(f)
            if g is None or va is None or vb is None:
                continue
            if correct(f, va, vb) and not correct(f, g, va) and not correct(f, g, vb):
                rows.append({"id": rid, "field": f, "gt": g})
    return rows


def sample(ids: list[str], n: int, seed: int) -> list[str]:
    """n receipts drawn at random, independent of any system's answers."""
    import random

    return sorted(random.Random(seed).sample(sorted(ids), n))


COLOURS = {"seller": "#d62728", "address": "#1f77b4", "date": "#2ca02c", "time": "#2ca02c", "total": "#9467bd"}


def crop(img: Image.Image, gt: dict, field: str, pad: int = 30) -> Image.Image | None:
    boxes = [b["bbox"] for b in gt["boxes"] if b["label"] == FIELD_LABEL[field] and b["bbox"]]
    if not boxes:
        return None
    x0 = max(0, min(b[0] for b in boxes) - pad)
    y0 = max(0, min(b[1] for b in boxes) - pad)
    x1 = min(img.width, max(b[0] + b[2] for b in boxes) + pad)
    y1 = min(img.height, max(b[1] + b[3] for b in boxes) + pad)
    c = img.crop((x0, y0, x1, y1))
    scale = min(2.5, 1100 / max(c.width, 1), 260 / max(c.height, 1))
    return c.resize((max(1, int(c.width * scale)), max(1, int(c.height * scale))))


def receipt_sheet(
    image_path: Path, gt: dict, fields: list[str], systems: dict[str, dict], font_path: str | None
) -> Image.Image:
    """The whole receipt with the annotated boxes drawn, and per field: the enlarged box, the
    annotation and each system's answer."""
    img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    full = img.copy()
    d = ImageDraw.Draw(full)
    for b in gt["boxes"]:
        f = next((k for k, v in FIELD_LABEL.items() if v == b["label"]), None)
        if b["bbox"] and f:
            x, y, w, h = b["bbox"]
            d.rectangle((x, y, x + w, y + h), outline=COLOURS[f], width=max(3, img.width // 300))
    full.thumbnail((700, 1500))
    font = ImageFont.truetype(font_path, 20) if font_path else ImageFont.load_default()
    small = ImageFont.truetype(font_path, 17) if font_path else font
    blocks = []
    for f in fields:
        c = crop(img, gt, f)
        lines = [(f"{f}   annotation: {gt.get(f)!r}", font, COLOURS[f])]
        lines += [(f"   {s}: {p.get(gt['id'], {}).get(f)!r}", small, "black") for s, p in systems.items()]
        ch = c.height if c else 0
        block = Image.new("RGB", (1120, ch + 26 * len(lines) + 24), "white")
        if c:
            block.paste(c, (0, 0))
        bd = ImageDraw.Draw(block)
        for i, (text, fnt, col) in enumerate(lines):
            bd.text((6, ch + 6 + 26 * i), text, fill=col, font=fnt)
        blocks.append(block)
    right_h = sum(b.height for b in blocks)
    out = Image.new("RGB", (full.width + 1140, max(full.height, right_h) + 40), "white")
    out.paste(full, (0, 40))
    ImageDraw.Draw(out).text((6, 8), gt["id"], fill="black", font=font)
    y = 40
    for b in blocks:
        out.paste(b, (full.width + 20, y))
        y += b.height
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--splits", type=Path, default=Path("eval/splits.json"))
    ap.add_argument("--runs", type=Path, required=True, help="folder with one <system>.preds.json per system")
    ap.add_argument("--systems", help="comma list of systems to show (default: all in --runs)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--select", choices=["consensus", "random"], required=True)
    ap.add_argument("--pair", default="gpt-6-luna-p3,glm-ocr+luna", help="the two systems for --select consensus")
    ap.add_argument("--n", type=int, default=40, help="receipts for --select random")
    ap.add_argument("--seed", type=int, default=2021)
    ap.add_argument("--font", default=None, help="a TTF with Vietnamese glyphs for the captions")
    a = ap.parse_args()
    splits = json.loads(a.splits.read_text(encoding="utf-8"))
    ids = splits["test_seen"] + splits["test_unseen"]
    with open(a.gt, encoding="utf-8") as f:
        gts = {g["id"]: g for g in map(json.loads, f) if g["id"] in set(ids)}
    found = sorted(p.name.removesuffix(".preds.json") for p in a.runs.glob("*.preds.json"))
    names = a.systems.split(",") if a.systems else found
    systems = {s: json.loads((a.runs / f"{s}.preds.json").read_text(encoding="utf-8")) for s in names}
    if a.select == "consensus":
        rows = consensus(gts, systems, tuple(a.pair.split(",")))
    else:
        rows = [{"id": r, "field": f, "gt": gts[r].get(f)} for r in sample(ids, a.n, a.seed) for f in N.FIELDS]
    by_receipt: dict[str, list[str]] = {}
    for row in rows:
        by_receipt.setdefault(row["id"], []).append(row["field"])
    a.out.mkdir(parents=True, exist_ok=True)
    for i, (rid, fields) in enumerate(by_receipt.items()):
        sheet = receipt_sheet(a.images / rid, gts[rid], fields, systems, a.font)
        sheet.save(a.out / f"{i:03d}_{rid.removesuffix('.jpg')}.jpg", quality=90)
    (a.out / "fields.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} fields on {len(by_receipt)} receipts")


if __name__ == "__main__":
    main()
