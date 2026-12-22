"""Draw the demo's sample receipts: invented shops, printed with a system font and photographed on a table.

MC-OCR images may not be redistributed, so the page offers these instead. Every name, address and
amount on them is made up.

    python deploy/sample_receipts.py --out web/samples
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path("/System/Library/Fonts/Supplemental")
REGULAR, BOLD = FONTS / "Courier New.ttf", FONTS / "Courier New Bold.ttf"

RECEIPTS = {
    "tap-hoa": {
        "head": ["TẠP HOÁ NHÀ MÂY", "Số 12 Đường Số 7, P. Tân Thuận", "Quận 7, TP. Hồ Chí Minh", "ĐT: 028 0000 1234"],
        "title": "HOÁ ĐƠN BÁN HÀNG",
        "meta": ["Số HĐ: 000318", "Ngày: 14/11/2026   Giờ: 18:42", "Thu ngân: Quầy 1"],
        "items": [
            ("Sữa tươi không đường 1L", 2, 32_000),
            ("Bánh mì sandwich", 1, 18_500),
            ("Trứng gà (hộp 10)", 1, 36_000),
            ("Nước suối 500ml", 4, 5_000),
            ("Mì gói tôm chua cay", 5, 4_200),
        ],
        "discount": 5_000,
        "cash": 200_000,
    },
    "ca-phe": {
        "head": ["CÀ PHÊ GÓC PHỐ ĐỎ", "45 Ngõ Trạm, Hoàn Kiếm, Hà Nội"],
        "title": "PHIẾU THANH TOÁN",
        "meta": ["Bàn: 06   Khách: 3", "Giờ vào: 09:05", "In lúc: 09:58 ngày 03/12/2026"],
        "items": [
            ("Cà phê trứng", 2, 45_000),
            ("Bạc xỉu", 1, 35_000),
            ("Bánh croissant bơ", 2, 28_000),
        ],
        "discount": 0,
        "cash": 0,
    },
}


def money(v: int) -> str:
    return f"{v:,}".replace(",", ".")


def print_receipt(spec: dict, scale: int = 2) -> Image.Image:
    """The paper strip, as a thermal printer would print it."""
    width = 560 * scale
    f = ImageFont.truetype(str(REGULAR), 22 * scale)
    fb = ImageFont.truetype(str(BOLD), 24 * scale)
    fh = ImageFont.truetype(str(BOLD), 30 * scale)
    lines: list[tuple[str, ImageFont.FreeTypeFont, str]] = []  # text, font, align
    lines.append((spec["head"][0], fh, "c"))
    lines += [(s, f, "c") for s in spec["head"][1:]]
    lines.append(("", f, "l"))
    lines.append((spec["title"], fb, "c"))
    lines += [(s, f, "l") for s in spec["meta"]]
    lines.append(("-" * 38, f, "l"))
    subtotal = 0
    for name, qty, price in spec["items"]:
        amount = qty * price
        subtotal += amount
        lines.append((name, f, "l"))
        lines.append((f"  {qty} x {money(price)}|{money(amount)}", f, "lr"))
    lines.append(("-" * 38, f, "l"))
    total = subtotal - spec["discount"]
    lines.append((f"Tổng tiền hàng:|{money(subtotal)}", f, "lr"))
    if spec["discount"]:
        lines.append((f"Giảm giá:|-{money(spec['discount'])}", f, "lr"))
    lines.append((f"TỔNG THANH TOÁN:|{money(total)}", fb, "lr"))
    if spec["cash"]:
        lines.append((f"Tiền khách đưa:|{money(spec['cash'])}", f, "lr"))
        lines.append((f"Tiền thối lại:|{money(spec['cash'] - total)}", f, "lr"))
    lines.append(("", f, "l"))
    lines.append(("Cảm ơn quý khách, hẹn gặp lại!", f, "c"))

    step = 34 * scale
    paper = Image.new("L", (width, (100 + 34 * len(lines)) * scale), 246)
    d = ImageDraw.Draw(paper)
    y, m = 40 * scale, 28 * scale
    for text, font, align in lines:
        if align == "lr":
            left, right = text.split("|")
            d.text((m, y), left, font=font, fill=28)
            d.text((width - m, y), right, font=font, fill=28, anchor="ra")
        elif align == "c":
            d.text((width / 2, y), text, font=font, fill=28, anchor="ma")
        else:
            d.text((m, y), text, font=font, fill=28)
        y += step
    return paper


def photograph(paper: Image.Image, seed: int) -> Image.Image:
    """On a wooden-brown table, slightly turned, lit unevenly and a little soft, as phone photos are."""
    rnd = random.Random(seed)
    w, h = paper.size
    table = Image.new("RGB", (w + w // 2, h + h // 6), (122, 92, 66))
    noise = Image.effect_noise(table.size, 18).convert("RGB")
    table = Image.blend(table, noise, 0.12)
    angle = rnd.uniform(-2.5, 2.5)
    strip = paper.convert("RGB").rotate(angle, expand=True, fillcolor=(0, 0, 0))
    mask = Image.new("L", paper.size, 255).rotate(angle, expand=True)
    shadow = Image.new("RGB", strip.size, (40, 28, 20))
    ox, oy = (table.width - strip.width) // 2, (table.height - strip.height) // 2
    table.paste(shadow, (ox + 20, oy + 28), mask.filter(ImageFilter.GaussianBlur(20)))
    table.paste(strip, (ox, oy), mask)
    big = max(table.size) * 2
    light = Image.linear_gradient("L").resize((big, big)).rotate(30).filter(ImageFilter.GaussianBlur(80))
    x0, y0 = (big - table.width) // 2, (big - table.height) // 2
    light = light.crop((x0, y0, x0 + table.width, y0 + table.height))
    table = Image.composite(table, Image.blend(table, Image.new("RGB", table.size, (20, 16, 12)), 0.35), light)
    return table.filter(ImageFilter.GaussianBlur(1.1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path("web/samples"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for i, (name, spec) in enumerate(RECEIPTS.items()):
        img = photograph(print_receipt(spec), seed=i)
        img.save(args.out / f"{name}.jpg", quality=86)
        print(args.out / f"{name}.jpg", img.size)


if __name__ == "__main__":
    main()
