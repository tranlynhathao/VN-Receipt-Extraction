"""Run open OCR models over the test receipts on a GPU (Kaggle T4).

Each system writes one JSON line per receipt to OUT/<system>.jsonl: the model's raw output and the
seconds it took. Systems run on separate GPUs in parallel when more than one is present.

  ocr-text systems read the whole receipt as text; fields are extracted from that text later.
  glm-ocr-kie asks GLM-OCR for the fields directly with its JSON information-extraction prompt.

Environment: DATA (folder with img/ and splits.json), OUT, SYSTEMS (comma list), LIMIT (per split,
0 for all), SPLITS (comma list), DTYPE (float32 or float16), RESUME (folder with earlier <system>.jsonl
files, default DATA/resume: receipts already read there are copied and skipped).

Generation stops early when the output starts repeating itself (the same span of 8 or more tokens four
times in a row); such loops otherwise run to the token limit.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path


def looping(seq: list[int], min_period: int = 8, max_period: int = 64, times: int = 4) -> bool:
    """True when the tail of seq is one span of min_period..max_period tokens repeated `times` times."""
    for p in range(min_period, max_period + 1):
        if len(seq) < p * times:
            break
        tail = seq[-p:]
        if all(seq[-(k + 1) * p : len(seq) - k * p] == tail for k in range(1, times)):
            return True
    return False


def find_data() -> Path:
    """DATA, or the folder under /kaggle/input that holds splits.json (its mount path varies)."""
    if os.environ.get("DATA"):
        return Path(os.environ["DATA"])
    return next(Path("/kaggle/input").rglob("splits.json")).parent


SYSTEMS = {
    "paddleocr-vl-1.6": ("PaddlePaddle/PaddleOCR-VL-1.6", "OCR:", 2048),
    "senocr-vi": ("VietAlphaLabs/SenOCR-Vi", "OCR:", 2048),
    "glm-ocr": ("zai-org/GLM-OCR", "Text Recognition:", 2048),
    "glm-ocr-kie": (
        "zai-org/GLM-OCR",
        '请按下列JSON格式输出图中信息:\n{\n    "seller": "",\n    "address": "",\n    "date": "",\n    "time": "",\n'
        '    "total": ""\n}',
        384,
    ),
}


def run(system: str, ids: list[str], data: Path, out: Path, device: str, dtype_name: str) -> None:
    import torch
    from PIL import Image, ImageOps
    from transformers import AutoModelForImageTextToText, AutoProcessor, StoppingCriteria, StoppingCriteriaList

    class StopLoop(StoppingCriteria):
        def __call__(self, input_ids, scores, **kwargs):
            return looping(input_ids[0].tolist()[-64 * 4 :])

    repo, prompt, max_new = SYSTEMS[system]
    dtype = getattr(torch, dtype_name)
    model = AutoModelForImageTextToText.from_pretrained(repo, dtype=dtype).to(device).eval()
    processor = AutoProcessor.from_pretrained(repo)
    path = out / f"{system}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(line)["id"] for line in path.open() if line.strip()}
    with path.open("a") as f:
        for n, rid in enumerate(ids, 1):
            if rid in done:
                continue
            img = ImageOps.exif_transpose(Image.open(data / "img" / rid)).convert("RGB")
            img.thumbnail((1600, 1600))
            messages = [
                {"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": prompt}]}
            ]
            inputs = processor.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt"
            ).to(device)
            t0 = time.perf_counter()
            with torch.inference_mode():
                gen = model.generate(
                    **inputs,
                    max_new_tokens=max_new,
                    do_sample=False,
                    use_cache=True,
                    stopping_criteria=StoppingCriteriaList([StopLoop()]),
                )
            secs = time.perf_counter() - t0
            text = processor.decode(gen[0][inputs["input_ids"].shape[-1] :], skip_special_tokens=True)
            new_tokens = int(gen.shape[-1] - inputs["input_ids"].shape[-1])
            f.write(
                json.dumps(
                    {"id": rid, "text": text, "seconds": round(secs, 2), "new_tokens": new_tokens}, ensure_ascii=False
                )
                + "\n"
            )
            f.flush()
            print(f"{system} {n}/{len(ids)} {secs:.1f}s {new_tokens} tok", flush=True)


def main() -> None:
    data = find_data()
    out = Path(os.environ.get("OUT", "/kaggle/working/out"))
    out.mkdir(parents=True, exist_ok=True)
    systems = os.environ.get("SYSTEMS", ",".join(SYSTEMS)).split(",")
    limit = int(os.environ.get("LIMIT", "0"))
    splits = json.loads((data / "splits.json").read_text())
    ids = []
    for name in os.environ.get("SPLITS", "test_seen,test_unseen").split(","):
        ids += splits[name][:limit] if limit else splits[name]
    dtype = os.environ.get("DTYPE", "float32")
    resume = Path(os.environ.get("RESUME") or data / "resume")
    if len(sys.argv) <= 2:
        for s in systems:
            src = resume / f"{s}.jsonl"
            if not src.exists():  # folder upload may land elsewhere under the input mount
                src = next(data.parent.rglob(f"{s}.jsonl"), src)
            if src.exists() and not (out / src.name).exists():
                shutil.copy(src, out / src.name)
                print("resumed", s, sum(1 for _ in src.open()), "receipts from", src, flush=True)

    if len(sys.argv) > 2:  # child process: one system on one GPU
        run(sys.argv[1], ids, data, out, sys.argv[2], dtype)
        return

    import subprocess
    import threading

    import torch

    gpus = max(torch.cuda.device_count(), 1)
    queues: list[list[str]] = [[] for _ in range(gpus)]
    for i, s in enumerate(systems):
        queues[i % gpus].append(s)
    codes: dict[str, int] = {}

    def worker(gpu: int, queue: list[str]) -> None:
        for s in queue:  # one model at a time on this GPU
            codes[s] = subprocess.run([sys.executable, __file__, s, f"cuda:{gpu}"]).returncode

    threads = [threading.Thread(target=worker, args=(g, q)) for g, q in enumerate(queues) if q]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print("exit codes", codes)


if __name__ == "__main__":
    main()
