"""Build the demo page as a static site for GitHub Pages; receipts go to the API on Modal.

Opening the page costs nothing: the server on Modal starts only when a visitor reaches for a receipt.

    python deploy/build_static.py --api https://<workspace>--vn-receipt-reader-web.modal.run --out _site
"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build(api: str, out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "web", out)
    page = out / "index.html"
    html, n = re.subn(r'(<meta name="vndoc-api" content=")[^"]*(")', rf"\g<1>{api}\g<2>", page.read_text("utf-8"))
    if n != 1:
        raise SystemExit("index.html has no vndoc-api meta tag")
    page.write_text(html, encoding="utf-8")
    (out / ".nojekyll").write_text("")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--api", required=True, help="origin of the API, e.g. the Modal URL")
    ap.add_argument("--out", type=Path, default=ROOT / "_site")
    args = ap.parse_args()
    build(args.api.rstrip("/"), args.out)
    print(f"static site written to {args.out}")


if __name__ == "__main__":
    main()
