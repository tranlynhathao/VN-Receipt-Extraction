"""The two-stage pipeline of the course (AIO2025 project 7.2) as a baseline, on a GPU (Kaggle T4).

1. A YOLO11 detector is trained on the train split to find the four field regions directly
   (seller, address, timestamp, total), using the annotated boxes.
2. A CRNN (ResNet-18 features, BiLSTM, CTC) is trained on crops of those boxes to read them.
   VietOCR's pretrained Vietnamese recogniser reads the same crops as a second variant, when its
   weights can be downloaded.
3. On the test splits, boxes are read top to bottom and joined per field; the raw strings go to
   OUT/baseline-<reader>.jsonl and are normalised on the Mac like every other system.

Ultralytics is AGPL-3.0; it is installed here at run time and not part of this repository.
Environment: DATA (img/, gt.jsonl, splits.json), OUT, EPOCHS_DET, EPOCHS_REC.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import time
from pathlib import Path

OUT = Path(os.environ.get("OUT", "/kaggle/working/out"))
WORK = Path(os.environ.get("WORK", "/kaggle/working/work"))


def find_data() -> Path:
    """DATA, or the folder under /kaggle/input that holds splits.json (its mount path varies)."""
    if os.environ.get("DATA"):
        return Path(os.environ["DATA"])
    return next(Path("/kaggle/input").rglob("splits.json")).parent


DATA = find_data()
CLASSES = ["seller", "address", "timestamp", "total"]


def load():
    gts = {g["id"]: g for g in map(json.loads, (DATA / "gt.jsonl").open())}
    splits = json.loads((DATA / "splits.json").read_text())
    return gts, splits


# ---------------------------------------------------------------- detector


def yolo_dataset(gts, splits) -> Path:
    from PIL import Image

    root = WORK / "yolo"
    for part, ids in (("train", splits["train"]), ("val", splits["val"])):
        (root / "images" / part).mkdir(parents=True, exist_ok=True)
        (root / "labels" / part).mkdir(parents=True, exist_ok=True)
        for rid in ids:
            src = DATA / "img" / rid
            os.symlink(src, root / "images" / part / rid)
            w, h = Image.open(src).size
            lines = []
            for b in gts[rid]["boxes"]:
                if not b["bbox"]:
                    continue
                x, y, bw, bh = b["bbox"]
                cx, cy = (x + bw / 2) / w, (y + bh / 2) / h
                lines.append(f"{CLASSES.index(b['label'])} {cx:.6f} {cy:.6f} {bw / w:.6f} {bh / h:.6f}")
            (root / "labels" / part / (Path(rid).stem + ".txt")).write_text("\n".join(lines))
    yaml = root / "data.yaml"
    yaml.write_text(f"path: {root}\ntrain: images/train\nval: images/val\nnames: {CLASSES}\n")
    return yaml


def train_detector(yaml: Path):
    from ultralytics import YOLO

    model = YOLO("yolo11s.pt")
    model.train(
        data=str(yaml),
        epochs=int(os.environ.get("EPOCHS_DET", 80)),
        imgsz=1024,
        batch=8,
        device=0,
        project=str(WORK),
        name="det",
        fliplr=0.0,
        mosaic=0.5,
        degrees=5,
        verbose=False,
        plots=False,
    )
    return YOLO(str(WORK / "det" / "weights" / "best.pt"))


# ---------------------------------------------------------------- recogniser

H, W = 32, 320


def crops(gts, ids):
    from PIL import Image

    out = []
    for rid in ids:
        img = Image.open(DATA / "img" / rid).convert("RGB")
        for b in gts[rid]["boxes"]:
            if b["bbox"] and b["text"]:
                x, y, bw, bh = b["bbox"]
                out.append((img.crop((x, y, x + bw, y + bh)), b["text"]))
    return out


def to_tensor(img):
    import numpy as np
    import torch

    img = img.convert("L")
    w = max(1, min(W, round(img.width * H / max(img.height, 1))))
    img = img.resize((w, H))
    arr = np.full((H, W), 255, dtype=np.uint8)
    arr[:, :w] = np.asarray(img)
    return torch.from_numpy(arr).float().div(255).sub(0.5).div(0.5)[None]


def make_crnn(n_classes: int):
    import torch.nn as nn
    import torchvision

    class CRNN(nn.Module):
        def __init__(self):
            super().__init__()
            r = torchvision.models.resnet18(weights="IMAGENET1K_V1")
            r.conv1 = nn.Conv2d(1, 64, 7, 2, 3, bias=False)
            r.layer3[0].conv1.stride = (2, 1)
            r.layer3[0].downsample[0].stride = (2, 1)
            r.layer4[0].conv1.stride = (2, 1)
            r.layer4[0].downsample[0].stride = (2, 1)
            self.cnn = nn.Sequential(r.conv1, r.bn1, r.relu, r.layer1, r.layer2, r.layer3, r.layer4)
            self.rnn = nn.LSTM(512, 256, num_layers=2, bidirectional=True, batch_first=True, dropout=0.2)
            self.fc = nn.Linear(512, n_classes)

        def forward(self, x):
            f = self.cnn(x).mean(2).permute(0, 2, 1)  # B, T, C
            return self.fc(self.rnn(f)[0])  # B, T, K

    return CRNN()


def train_crnn(train, val):
    import torch
    import torch.nn as nn

    charset = sorted({c for _, t in train + val for c in t})
    idx = {c: i + 1 for i, c in enumerate(charset)}  # 0 is the CTC blank
    model = make_crnn(len(charset) + 1).cuda()
    opt = torch.optim.AdamW(model.parameters(), 1e-3, weight_decay=1e-4)
    epochs = int(os.environ.get("EPOCHS_REC", 60))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 1e-3, total_steps=epochs * (len(train) // 32 + 1))
    ctc = nn.CTCLoss(zero_infinity=True)
    xs = [to_tensor(im) for im, _ in train]
    ys = [t for _, t in train]
    for ep in range(epochs):
        model.train()
        order = list(range(len(xs)))
        random.shuffle(order)
        for i in range(0, len(order), 32):
            bi = order[i : i + 32]
            x = torch.stack([xs[j] for j in bi]).cuda()
            tgt = [torch.tensor([idx[c] for c in ys[j]]) for j in bi]
            logp = model(x).log_softmax(2).permute(1, 0, 2)
            loss = ctc(logp, torch.cat(tgt), torch.full((len(bi),), logp.shape[0]), torch.tensor([len(t) for t in tgt]))
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5)
            opt.step()
            sched.step()
        if ep % 10 == 9 or ep == epochs - 1:
            print(f"crnn epoch {ep + 1} loss {loss.item():.3f} val CER {cer(model, charset, val):.3f}", flush=True)
    return model, charset


def decode(model, charset, images):
    import torch

    model.eval()
    with torch.inference_mode():
        x = torch.stack([to_tensor(im) for im in images]).cuda()
        best = model(x).argmax(2).cpu().tolist()
    out = []
    for seq in best:
        s, prev = [], 0
        for k in seq:
            if k != prev and k != 0:
                s.append(charset[k - 1])
            prev = k
        out.append("".join(s))
    return out


def cer(model, charset, pairs) -> float:
    from rapidfuzz.distance import Levenshtein

    preds = [p for i in range(0, len(pairs), 64) for p in decode(model, charset, [im for im, _ in pairs[i : i + 64]])]
    return sum(Levenshtein.distance(p, t) for p, (_, t) in zip(preds, pairs, strict=True)) / sum(
        len(t) for _, t in pairs
    )


def vietocr_reader():
    try:
        from vietocr.tool.config import Cfg
        from vietocr.tool.predictor import Predictor

        cfg = Cfg.load_config_from_name("vgg_transformer")
        cfg["device"] = "cuda:0"
        cfg["predictor"]["beamsearch"] = False
        p = Predictor(cfg)
        return lambda images: [p.predict(im) for im in images]
    except Exception as e:  # weights host unreachable, or the package failed to install
        print("VietOCR unavailable:", repr(e)[:300], flush=True)
        return None


# ---------------------------------------------------------------- end to end


def run_pipeline(detector, readers: dict, gts, ids):
    from PIL import Image

    files = {name: (OUT / f"baseline-{name}.jsonl").open("w") for name in readers}
    for n, rid in enumerate(ids, 1):
        img = Image.open(DATA / "img" / rid).convert("RGB")
        t0 = time.perf_counter()
        det = detector.predict(img, imgsz=1024, conf=0.25, verbose=False)[0]
        boxes = sorted(
            (
                (int(c), float(s), [float(v) for v in xyxy])
                for c, s, xyxy in zip(
                    det.boxes.cls.tolist(), det.boxes.conf.tolist(), det.boxes.xyxy.tolist(), strict=True
                )
            ),
            key=lambda b: (b[2][1], b[2][0]),
        )
        t_det = time.perf_counter() - t0
        crops_ = [img.crop(tuple(b[2])) for b in boxes]
        for name, read in readers.items():
            t1 = time.perf_counter()
            texts = read(crops_) if crops_ else []
            fields: dict[str, list[str]] = {c: [] for c in CLASSES}
            conf: dict[str, float] = {}
            for (c, s, _), t in zip(boxes, texts, strict=True):
                fields[CLASSES[c]].append(t)
                conf[CLASSES[c]] = min(conf.get(CLASSES[c], 1.0), s)
            rec = {
                "id": rid,
                "fields": {k: (", " if k == "address" else " ").join(v) for k, v in fields.items()},
                "confidence": conf,
                "seconds": round(t_det + time.perf_counter() - t1, 3),
            }
            files[name].write(json.dumps(rec, ensure_ascii=False) + "\n")
        if n % 50 == 0:
            print(f"pipeline {n}/{len(ids)}", flush=True)
    for f in files.values():
        f.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    random.seed(0)
    gts, splits = load()
    detector = train_detector(yolo_dataset(gts, splits))
    shutil.copy(WORK / "det" / "results.csv", OUT / "det_results.csv")
    train, val = crops(gts, splits["train"]), crops(gts, splits["val"])
    print(f"{len(train)} training crops, {len(val)} validation crops", flush=True)
    crnn, charset = train_crnn(train, val)
    readers = {"crnn": lambda ims: [t for i in range(0, len(ims), 64) for t in decode(crnn, charset, ims[i : i + 64])]}
    if (v := vietocr_reader()) is not None:
        readers["vietocr"] = v
        from rapidfuzz.distance import Levenshtein

        sample = val[:400]
        pv = v([im for im, _ in sample])
        print(
            "vietocr val CER",
            sum(Levenshtein.distance(p, t) for p, (_, t) in zip(pv, sample, strict=True))
            / sum(len(t) for _, t in sample),
            flush=True,
        )
    run_pipeline(detector, readers, gts, splits["test_seen"] + splits["test_unseen"])
    print("done", flush=True)


if __name__ == "__main__":
    main()
