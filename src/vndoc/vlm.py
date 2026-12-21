"""Read a receipt image with a vision LLM behind an OpenAI-compatible API.

Configuration comes from the environment: LLM_API_KEY, LLM_MODEL, LLM_BASE_URL, and optional
LLM_PRICE_IN / LLM_PRICE_OUT (USD per million tokens) to report the cost of each call.
"""

from __future__ import annotations

import base64
import io
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from openai import OpenAI
from PIL import Image, ImageOps

from vndoc.schema import JSON_SCHEMA, Extraction

PROMPT = """You read Vietnamese retail receipts photographed with a phone.
Return the five fields below as JSON. Copy text exactly as printed, with its Vietnamese diacritics; do not fix spelling, translate or expand abbreviations.

- seller: the shop or brand name printed at the top (not the cashier, not the customer).
- address: the shop's address, all of its lines joined with ", ", without a caption such as "Địa chỉ:" or "ĐC:".
- date: the date of the sale as printed.
- time: the time of the sale as printed.
- total: the final amount the customer pays, as printed (for example "74.000"). Not the subtotal before discount, not the cash given, not the change.

When a field is not printed or cannot be read, give null; never guess or fill it from what is typical.
confidence is your probability, from 0 to 1, that the value is exactly right."""


# p2 adds three conventions of the MC-OCR annotation, found on the validation split (not on test).
PROMPT_P2 = PROMPT.replace(
    "- seller: the shop or brand name printed at the top (not the cashier, not the customer).",
    '- seller: the shop or brand name printed at the top (not the cashier, not the customer), with the branch name when it is printed as part of the name ("Co.op Food HN VAN KHE"). On a card-payment slip the seller is the merchant after "Tên đại lý" / "Merchant", not the bank whose logo is at the top.',
).replace(
    '- address: the shop\'s address, all of its lines joined with ", ", without a caption such as "Địa chỉ:" or "ĐC:".',
    '- address: the shop\'s address, all of its lines joined with ", ", without a caption such as "Địa chỉ:" or "ĐC:". Include a branch line printed just above the street address ("VM+ QNH 112 Thanh Niên"). On a card-payment slip it is the merchant\'s address.',
)
PROMPT_P3 = PROMPT_P2.replace(
    "On a card-payment slip the seller is the merchant",
    'A branch code line such as "VM+ QNH 112 Thanh Niên" belongs to the address, not to the seller. On a card-payment slip the seller is the merchant',
)
PROMPTS = {"p1": PROMPT, "p2": PROMPT_P2, "p3": PROMPT_P3}

TEXT_PROMPT = PROMPT_P3.replace(
    "You read Vietnamese retail receipts photographed with a phone.",
    "You are given the text an OCR model read from a photo of a Vietnamese retail receipt. It may contain reading errors.",
).replace("Copy text exactly as printed", "Copy text exactly as it appears in the OCR text")


@dataclass
class Config:
    model_name: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", ""))
    prompt: str = field(default_factory=lambda: os.environ.get("LLM_PROMPT", "p3"))
    base_url: str | None = field(default_factory=lambda: os.environ.get("LLM_BASE_URL") or None)
    api_key: str | None = field(default_factory=lambda: os.environ.get("LLM_API_KEY") or None)
    price_in: float = field(default_factory=lambda: float(os.environ.get("LLM_PRICE_IN", 0) or 0))
    price_out: float = field(default_factory=lambda: float(os.environ.get("LLM_PRICE_OUT", 0) or 0))
    reasoning_effort: str | None = field(default_factory=lambda: os.environ.get("LLM_REASONING_EFFORT") or None)
    max_side: int = 1600
    timeout: float = 60.0


def encode(image: Image.Image | Path | bytes, max_side: int) -> str:
    """JPEG data URL, upright (EXIF applied) and no longer than max_side pixels."""
    if isinstance(image, Path):
        src = Image.open(image)
    elif isinstance(image, bytes):
        src = Image.open(io.BytesIO(image))
    else:
        src = image
    img = ImageOps.exif_transpose(src).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class Reader:
    def __init__(self, config: Config | None = None):
        self.config = config or Config()
        self._client: OpenAI | None = None

    @property
    def client(self) -> OpenAI:
        """Created on first use, so scoring cached answers needs no API key."""
        if self._client is None:
            self._client = OpenAI(
                base_url=self.config.base_url, api_key=self.config.api_key, timeout=self.config.timeout, max_retries=2
            )
        return self._client

    def read(self, image: Image.Image | Path | bytes) -> dict:
        """One call on the image: the extraction, its normalised values, tokens, cost and latency."""
        url = encode(image, self.config.max_side)
        content = [{"type": "image_url", "image_url": {"url": url, "detail": "high"}}]
        return self._call(PROMPTS[self.config.prompt], content)

    def read_text(self, text: str) -> dict:
        """The same fields from text another OCR model produced (no image is sent)."""
        return self._call(TEXT_PROMPT, text)

    def _call(self, system: str, content) -> dict:
        extra = {"reasoning_effort": self.config.reasoning_effort} if self.config.reasoning_effort else {}
        t0 = time.perf_counter()
        resp = self.client.chat.completions.create(
            model=self.config.model_name,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": content}],
            response_format={"type": "json_schema", "json_schema": JSON_SCHEMA},
            **extra,
        )
        latency = time.perf_counter() - t0
        raw = resp.choices[0].message.content or "{}"
        extraction = Extraction.model_validate(json.loads(raw))
        tin = resp.usage.prompt_tokens if resp.usage else 0
        tout = resp.usage.completion_tokens if resp.usage else 0
        return {
            "raw": extraction.model_dump(),
            "pred": extraction.normalised(),
            "model": self.config.model_name,
            "tokens_in": tin,
            "tokens_out": tout,
            "cost_usd": (tin * self.config.price_in + tout * self.config.price_out) / 1e6,
            "latency_s": round(latency, 3),
        }
