"""The demo API: upload a receipt photo, get the five fields and where they are printed.

The vision LLM reads the values; a text-line OCR model on the CPU, run on the same upright image at
the same time, finds where each value is printed (vndoc.locate). Nothing is stored: the image lives
only for the request.

Environment: LLM_* as in vndoc.vlm, VNDOC_CORS_ORIGINS
(comma-separated), VNDOC_PER_HOUR / VNDOC_PER_DAY (reads per visitor) and VNDOC_DAY_CAP (reads per
day for everyone).

    uv run --group demo uvicorn vndoc.demo:app
"""

from __future__ import annotations

import asyncio
import io
import os
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, ImageOps, UnidentifiedImageError

from vndoc.locate import Line, locate
from vndoc.normalize import FIELDS
from vndoc.vlm import Config, Reader

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 40_000_000


class Quota:
    """Reads per visitor per hour and per day, and for everyone per day, kept in memory."""

    def __init__(self, per_hour: int, per_day: int, day_cap: int):
        self.per_hour, self.per_day, self.day_cap = per_hour, per_day, day_cap
        self.seen: dict[str, deque[float]] = defaultdict(deque)
        self.everyone: deque[float] = deque()
        self.lock = Lock()

    def take(self, who: str, now: float | None = None) -> str | None:
        """None when the read may go ahead (and is counted), else the reason it may not."""
        now = time.time() if now is None else now
        with self.lock:
            for q in (self.seen[who], self.everyone):
                while q and now - q[0] > 86400:
                    q.popleft()
            mine = self.seen[who]
            if len(self.everyone) >= self.day_cap:
                return "day"
            if len(mine) >= self.per_day:
                return "visitor-day"
            if sum(1 for t in mine if now - t <= 3600) >= self.per_hour:
                return "visitor-hour"
            mine.append(now)
            self.everyone.append(now)
            return None


@lru_cache(maxsize=1)
def line_reader():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def text_lines(img: Image.Image, max_side: int = 1280) -> list[Line]:
    """Text lines in the image's own pixels; the OCR runs on a copy no larger than max_side."""
    import numpy as np

    r = min(1.0, max_side / max(img.size))
    small = img.resize((round(img.width * r), round(img.height * r))) if r < 1 else img
    found, _ = line_reader()(np.asarray(small))
    return [Line.from_quad([(x / r, y / r) for x, y in quad], text) for quad, text, _ in found or []]


@lru_cache(maxsize=1)
def reader() -> Reader:
    return Reader(Config())


def open_image(data: bytes) -> Image.Image:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "too-large")
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise HTTPException(413, "too-many-pixels")
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise HTTPException(415, "not-an-image") from e
    return ImageOps.exif_transpose(img).convert("RGB")


def assemble(read: dict, lines: list[Line], size: tuple[int, int], locate_s: float) -> dict:
    """One answer per field: the printed value, its normalised form and where it is printed."""
    fields = {}
    for name in FIELDS:
        printed = read["raw"][name]["value"]
        boxes = locate(lines, name, printed)
        fields[name] = {
            "printed": printed,
            "value": read["pred"][name],
            "boxes": [[round(v, 1) for v in b] for b in boxes],
        }
    return {
        "width": size[0],
        "height": size[1],
        "fields": fields,
        "model": read["model"],
        "cost_usd": round(read["cost_usd"], 6),
        "latency_s": {"read": read["latency_s"], "locate": round(locate_s, 3)},
    }


def create_app() -> FastAPI:
    app = FastAPI(title="VN Receipt Extraction", docs_url=None, redoc_url=None)
    origins = [o for o in os.environ.get("VNDOC_CORS_ORIGINS", "").split(",") if o]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["*"])
    quota = Quota(
        int(os.environ.get("VNDOC_PER_HOUR", 20)),
        int(os.environ.get("VNDOC_PER_DAY", 60)),
        int(os.environ.get("VNDOC_DAY_CAP", 1000)),
    )
    pool = ThreadPoolExecutor(max_workers=8)

    @app.get("/api/health")
    def health() -> dict:
        line_reader()  # load the OCR model now, so the first read does not wait for it
        return {"ok": True, "model": reader().config.model_name}

    @app.post("/api/read")
    async def read(request: Request, image: UploadFile = File(...)) -> dict:
        data = await image.read(MAX_BYTES + 1)
        # decoding, OCR and the API call all run in the pool, so other requests are served meanwhile
        img = await asyncio.wrap_future(pool.submit(open_image, data))
        who = request.client.host if request.client else "?"
        refused = quota.take(who)
        if refused:
            raise HTTPException(429, refused)

        def find_lines():
            t0 = time.perf_counter()
            return text_lines(img), time.perf_counter() - t0

        found = pool.submit(find_lines)
        try:
            answer = await asyncio.wrap_future(pool.submit(reader().read, img))
        except Exception as e:  # the API refused or timed out; the visitor sees a plain message
            raise HTTPException(502, "reader-failed") from e
        lines, locate_s = await asyncio.wrap_future(found)
        return assemble(answer, lines, img.size, locate_s)

    return app


app = create_app()
