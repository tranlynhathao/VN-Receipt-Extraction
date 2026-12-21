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


def crop(image_path: Path, gt: dict, field: str, pad: int = 40) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(image_path)).convert("RGB")
    boxes = [b["bbox"] for b in gt["boxes"] if b["label"] == FIELD_LABEL[field] and b["bbox"]]
    if not boxes:  # nothing annotated: show the whole receipt
        img.thumbnail((900, 1400))
        return img
    x0 = max(0, min(b[0] for b in boxes) - pad)
    y0 = max(0, min(b[1] for b in boxes) - pad)
    x1 = min(img.width, max(b[0] + b[2] for b in boxes) + pad)
    y1 = min(img.height, max(b[1] + b[3] for b in boxes) + pad)
    c = img.crop((x0, y0, x1, y1))
    scale = min(3.0, 1000 / max(c.width, 1))
    return c.resize((int(c.width * scale), int(c.height * scale)))


def sheet(image_path: Path, gt: dict, row: dict, font_path: str | None) -> Image.Image:
    c = crop(image_path, gt, row["field"])
    lines = [f"{row['id']}  ·  {row['field']}", f"annotation: {row['gt']!r}"]
    lines += [f"{s}: {v!r}" for s, v in row["answers"].items()]
    font = ImageFont.truetype(font_path, 22) if font_path else ImageFont.load_default()
    h = 34 * len(lines) + 20
    out = Image.new("RGB", (max(c.width, 1000), c.height + h), "white")
    out.paste(c, (0, 0))
    d = ImageDraw.Draw(out)
    for i, line in enumerate(lines):
        d.text((12, c.height + 10 + 34 * i), line, fill="black", font=font)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gt", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--splits", type=Path, default=Path("eval/splits.json"))
    ap.add_argument("--runs", type=Path, required=True, help="folder with one <system>.preds.json per system")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--font", default=None, help="a TTF with Vietnamese glyphs for the captions")
    a = ap.parse_args()
    splits = json.loads(a.splits.read_text(encoding="utf-8"))
    ids = set(splits["test_seen"] + splits["test_unseen"])
    with open(a.gt, encoding="utf-8") as f:
        gts = {g["id"]: g for g in map(json.loads, f) if g["id"] in ids}
    systems = {p.name.removesuffix(".preds.json"): json.loads(p.read_text()) for p in a.runs.glob("*.preds.json")}
    rows = disputes(gts, systems)
    a.out.mkdir(parents=True, exist_ok=True)
    for i, row in enumerate(rows):
        sheet(a.images / row["id"], gts[row["id"]], row, a.font).save(a.out / f"{i:04d}_{row['field']}.jpg", quality=88)
    (a.out / "disputes.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} disputed fields from {len(systems)} systems")


if __name__ == "__main__":
    main()
