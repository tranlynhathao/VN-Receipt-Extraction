"""Serve the demo API on Modal: one CPU container that starts on the first request and stops when idle.

The OCR models ship inside the rapidocr wheel, so a cold start only loads them from disk.

    modal secret create vnlaw-openai LLM_API_KEY=...   # once; receipts are read by OpenAI
    modal deploy deploy/modal_app.py
"""

from __future__ import annotations

from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")  # rapidocr depends on the GUI build of OpenCV
    .uv_pip_install(requirements=[str(ROOT / "deploy" / "requirements.txt")])
    .add_local_dir(ROOT / "src", "/app/src")
)

app = modal.App("vn-receipt-reader", image=image)
SETTINGS = {
    "LLM_MODEL": "gpt-6-luna",
    "LLM_PROMPT": "p3",
    "LLM_BASE_URL": "https://api.openai.com/v1",
    "LLM_REASONING_EFFORT": "none",
    "LLM_PRICE_IN": "0.10",
    "LLM_PRICE_OUT": "0.50",
    "VNDOC_PER_HOUR": "20",
    "VNDOC_PER_DAY": "60",
    "VNDOC_DAY_CAP": "1000",
    # the static page on GitHub Pages calls the API from this origin
    "VNDOC_CORS_ORIGINS": "https://tranlynhathao.github.io",
}


@app.function(
    cpu=2,
    memory=2048,
    secrets=[modal.Secret.from_dict(SETTINGS), modal.Secret.from_name("vnlaw-openai")],
    max_containers=1,  # the read quota is kept in memory, so every visitor must reach the same container
    scaledown_window=60,  # stop one idle minute after the last request
    timeout=300,
)
@modal.concurrent(max_inputs=8)
@modal.asgi_app()
def web():
    import sys

    sys.path.insert(0, "/app/src")
    from vndoc.demo import app as api

    return api
