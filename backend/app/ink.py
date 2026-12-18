"""Use colour and cell geometry to cross-check the full-page OCR."""

import re
from functools import lru_cache

import cv2
import numpy as np

from .pages import line, rows


@lru_cache(1)
def reader():
    from rapidocr import RapidOCR

    return RapidOCR(
        params={
            "Det.limit_type": "max",
            "Det.limit_side_len": 960,
            "Rec.rec_batch_num": 1,
            "EngineConfig.onnxruntime.intra_op_num_threads": 1,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
    )


def refine(image, found, flags, native):
    w, h = image.size
    a = np.asarray(image)
    mask = ((a.max(2) - a.min(2) > 37) & (a.min(2) < 205)).astype("uint8")
    if mask.sum() < 120:
        return
    for x, y, width, height, count in cv2.connectedComponentsWithStats(mask)[2][1:]:
        if (
            width > 0.05 * w
            and height > 0.02 * h
            and 1.3 < width / height < 6
            and count < 0.3 * width * height
        ):
            flags.append(
                line(
                    "Ambiguous ink mark",
                    "review",
                    list(map(float, [x / w, y / h, (x + width) / w, (y + height) / h])),
                )
            )
    if not native:
        return
    # Only detect in ink-bearing strips. Accept each box in one core strip,
    # retaining padding on both sides for text across crop boundaries.
    blue = (cv2.subtract(a[:, :, 2], a[:, :, 0]) > 52) & (a[:, :, 0] < 170)
    ink = []
    step = 240
    for top in range(0, h, step):
        if blue[top : top + step].sum() < 65:
            continue
        xs = np.flatnonzero(blue[max(0, top - 40) : top + step + 40].any(axis=0))
        left = max(0, int(xs[0]) - 48)
        offset = max(0, top - 64)
        tile = image.crop(
            (left, offset, min(w, int(xs[-1]) + 48), min(h, top + step + 64))
        )
        engine = reader()
        result = engine(tile, use_det=True, use_cls=False)
        if not result.txts or getattr(result, "boxes", None) is None:
            continue
        for text, poly, score in zip(result.txts, result.boxes, result.scores):
            poly = poly + [left, offset]
            x, y = map(int, poly.min(0))
            r, b = map(int, poly.max(0))
            if (
                top <= (y + b) / 2 < top + step
                and r > x
                and b > y
                and 0.014 < mask[y:b, x:r].mean() < 0.35
            ):
                ink.append((x / w, y / h, r / w, b / h, text, float(score) * 100))
    if not ink:
        return
    register = any(
        re.search(r"(?i)description.*q(?:ty|uantity).*decision.*remarks", entry["text"])
        for entry in found
    )
    original = found.copy()
    for group in rows(ink):
        box = [
            min(c[0] for c in group),
            min(c[1] for c in group),
            max(c[2] for c in group),
            max(c[3] for c in group),
        ]
        nearby = [
            e for e in original if box[1] < (e["bbox"][1] + e["bbox"][3]) / 2 < box[3]
        ]
        if register and len(group) == 4:
            desc, qty, decision, remarks = [c[4] for c in group]
            if not qty.isdecimal():
                x, y, r, b = group[1][:4]
                dx, dy = 0.75 * (r - x), 0.2 * (b - y)
                crop = image.crop(
                    ((x - dx) * w, (y - dy) * h, (r + dx) * w, (b + dy) * h)
                )
                retry = engine(crop, use_det=False, use_cls=False)
                if retry.txts and retry.txts[0].isdecimal():
                    qty = retry.txts[0]
            x, _, r, _, _, confidence = group[2]
            if confidence < 95:
                alternative = " ".join(
                    word["text"]
                    for e in nearby
                    for word in e.get("words", [])
                    if x < (word["bbox"][0] + word["bbox"][2]) / 2 < r
                )
                if alternative.isalpha() and len(alternative) > len(decision):
                    decision = alternative
            entry = line(
                " | ".join([desc, qty, decision, remarks]),
                "handwritten",
                box,
                round(min(c[5] for c in group)),
            )
            entry["cells"] = dict(
                description=desc,
                quantity=int(qty) if qty.isdecimal() else None,
                decision=decision,
                remarks=remarks,
            )
            if not qty.isdecimal() or confidence < 95:
                flags.append(entry)
        elif len(group) == 1 and group[0][5] > 85 and len(group[0][4].split()) >= 2:
            text = group[0][4]
            if any(
                e["method"] == "handwritten"
                and e["confidence"] >= 75
                and len(e["text"]) > len(text) * 1.4
                for e in nearby
            ):
                continue
            entry = line(text, "handwritten", box, round(group[0][5]))
        else:
            continue
        found[:] = [
            e
            for e in found
            if e not in nearby
            or (
                "cells" not in entry
                and e["method"] != "handwritten"
                and not (box[0] <= e["bbox"][0] and e["bbox"][2] <= box[2])
            )
        ]
        found.append(entry)
    found.sort(key=lambda e: e["bbox"][1])
