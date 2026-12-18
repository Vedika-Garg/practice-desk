import os
import re
from io import BytesIO
from statistics import median

import pymupdf as fitz
from PIL import Image

from .limits import MAX_PAGES, MAX_PIXELS
from .provider import provider


class InvalidFile(Exception):
    pass


def line(text, method, box=None, confidence=None):
    return dict(text=text.strip(), method=method, bbox=box, confidence=confidence)


def rows(words):
    groups = []
    for item in sorted(words, key=lambda w: (w[1] + w[3]) / 2):
        mid = (item[1] + item[3]) / 2
        if not groups or abs(mid - groups[-1][0]) > max(
            0.002, (item[3] - item[1]) * 0.5
        ):
            groups.append((mid, []))
        groups[-1][1].append(item)
    for _, group in groups:
        yield sorted(group, key=lambda w: w[0])


def digital(page):
    w, h = page.rect.width, page.rect.height
    words = []
    angled = {}
    for block in page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )["blocks"]:
        for i, run in enumerate(block.get("lines", [])):
            if 0.015 < abs(run["dir"][1]) < 0.5:
                box = fitz.Rect(run["bbox"]) * page.rotation_matrix
                angled[block["number"], i] = line(
                    "".join(span["text"] for span in run["spans"]),
                    "handwritten",
                    [box.x0 / w, box.y0 / h, box.x1 / w, box.y1 / h],
                    100,
                )
    for x, y, r, b, s, block_id, line_id, *_ in page.get_text("words"):
        if (block_id, line_id) in angled:
            continue
        box = fitz.Rect(x, y, r, b) * page.rotation_matrix
        words.append((box.x0 / w, box.y0 / h, box.x1 / w, box.y1 / h, s, 100))
    return sorted(
        layout(words, "pdf") + list(angled.values()), key=lambda item: item["bbox"][1]
    )


def layout(words, method, transform=lambda b: b):
    result = []
    for row in rows(words):
        text = " ".join(x[4] for x in row)
        box = [
            min(x[0] for x in row),
            min(x[1] for x in row),
            max(x[2] for x in row),
            max(x[3] for x in row),
        ]
        data = line(
            text, method, transform(box), round(sum(x[5] for x in row) / len(row))
        )
        if method in ("ocr", "pdf"):
            data["words"] = [
                {"text": x[4], "bbox": transform(x[:4]), "confidence": round(x[5])}
                for x in row
            ]
        result.append(data)
    return result


def ink_note(image):
    """An isolated stroke band at a different angle from the printed line."""
    import numpy as np
    import tesserocr as tess

    a = np.asarray(image)
    blue = a[:, :, 2].astype(np.int16) - a[:, :, 0]
    ys, xs = np.where((blue > 52) & (a[:, :, 0] < 170))
    if len(xs) < 120:
        return None
    # Reject widely distributed coloured content, e.g. full handwritten tables.
    counts = np.bincount(ys, minlength=image.height)
    span = max(30, image.height // 16)
    start = int(np.argmax(np.convolve(counts, np.ones(span), mode="valid")))
    keep = (ys >= start) & (ys < start + span)
    if keep.mean() < 0.75:
        return None
    xs, ys = xs[keep], ys[keep]
    if np.ptp(xs) < image.width * 0.12:
        return None
    angle = float(np.degrees(np.arctan(np.polyfit(xs, ys, 1)[0])))
    if abs(angle) > 15:
        return None
    x, y, r, b = (
        max(0, min(xs) - 15),
        max(0, min(ys) - 10),
        min(image.width, max(xs) + 15),
        min(image.height, max(ys) + 12),
    )
    with tess.PyTessBaseAPI(
        path=os.getenv("TESSDATA_PREFIX", "/usr/share/tesseract-ocr/5/tessdata"), psm=7
    ) as api:
        candidates = []
        for threshold in (18, 20, 12):
            pixels = (255 - np.clip((blue[y:b, x:r] - threshold) * 6, 0, 255)).astype(
                "uint8"
            )
            crop = Image.fromarray(pixels).rotate(
                angle, expand=True, resample=Image.Resampling.BICUBIC, fillcolor=255
            )
            api.SetImage(crop.resize((crop.width * 3, crop.height * 3)))
            s = api.GetUTF8Text().strip()
            if len(s) > 4:
                candidates.append((api.MeanTextConf(), s))
        if candidates:
            conf, s = max(candidates)
            if conf >= 75:
                return line(
                    s,
                    "handwritten",
                    [
                        float(x / image.width),
                        float(y / image.height),
                        float(r / image.width),
                        float(b / image.height),
                    ],
                    conf,
                )


def split_quantity(words, gray, api):
    """Reread a merged quantity/unit only where neighbouring rows establish the column."""
    import cv2
    import numpy as np
    import tesserocr as tess

    table = list(rows(words))
    units = []
    for row in table:
        for qty, unit, price in zip(row, row[1:], row[2:]):
            if (
                qty[4].isdigit()
                and re.fullmatch(r"[A-Za-z]{1,6}", unit[4])
                and re.fullmatch(r"[\d,]+\.\d+", price[4])
            ):
                units.append((qty[0], unit[4]))
    corrected = {}
    for row in table:
        for token, price in zip(row, row[1:]):
            x, y, r, b, label, confidence = token
            if not label.isalpha() or not re.fullmatch(r"[\d,]+\.\d+", price[4]):
                continue
            matches = [
                unit
                for col, unit in units
                if abs(col - x) < 0.006
                and label.endswith(unit)
                and len(label) > len(unit)
            ]
            if len(matches) < 2 or len(set(matches)) != 1:
                continue
            h, w = gray.shape
            cell = gray[round(y * h) : round(b * h), round(x * w) : round(r * w)]
            if not cell.size:
                continue
            # Find the largest actual gap between glyphs rather than assuming
            # a character width or deriving missing values from money fields.
            _, bw = cv2.threshold(cell, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            columns = np.flatnonzero(bw.any(axis=0))
            if len(columns) < 2:
                continue
            gaps = np.diff(columns)
            idx = int(gaps.argmax())
            if gaps[idx] < max(2, 0.15 * cell.shape[0]):
                continue
            cut = int((columns[idx] + columns[idx + 1] + 1) // 2)
            api.SetPageSegMode(tess.PSM.SINGLE_WORD)
            api.SetVariable("tessedit_char_whitelist", "0123456789")
            readings = []
            padded = gray[
                max(0, round(y * h) - 2) : round(b * h) + 2,
                max(0, round(x * w) - 2) : round(x * w) + cut,
            ]
            for im in (cell[:, :cut], 255 - bw[:, :cut], padded):
                patch = cv2.copyMakeBorder(
                    im, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255
                )
                api.SetImage(
                    Image.fromarray(
                        cv2.resize(
                            patch, None, fx=5, fy=5, interpolation=cv2.INTER_CUBIC
                        )
                    )
                )
                readings.append((api.GetUTF8Text().strip(), api.MeanTextConf()))
            digits, score = max(readings, key=lambda a: a[1])
            if (
                digits.isdigit()
                and score >= 75
                and all(not d or d == digits for d, _ in readings)
            ):
                corrected[token] = (
                    x,
                    y,
                    r,
                    b,
                    digits + " " + matches[0],
                    min(score, confidence),
                )
    api.SetVariable("tessedit_char_whitelist", "")
    return [corrected.get(word, word) for word in words], {
        value[:4]: key[4] for key, value in corrected.items()
    }


def scanned(image, native=None):
    import cv2
    import numpy as np
    import tesserocr as tess

    path = os.getenv("TESSDATA_PREFIX", "/usr/share/tesseract-ocr/5/tessdata")
    cv2.setNumThreads(1)
    image.thumbnail((2400, 2400))
    if image.mode != "RGB":
        image = image.convert("RGB")
    original = image
    angle = 0
    with tess.PyTessBaseAPI(path=path, lang="osd", psm=tess.PSM.OSD_ONLY) as detector:
        detector.SetImage(image)
        info = detector.DetectOrientationScript()
        if info and info["orient_conf"] > 1:
            angle = info["orient_deg"]
    if angle:
        image = image.rotate(angle, expand=True, fillcolor="white")
    w, h = image.size
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    lines = cv2.HoughLinesP(
        cv2.Canny(gray, 50, 150),
        1,
        np.pi / 720,
        90,
        minLineLength=max(40, w // 4),
        maxLineGap=20,
    )
    degrees = (
        []
        if lines is None
        else [
            float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
            for x1, y1, x2, y2 in lines.reshape(-1, 4)
            if x2 > x1 and abs(y2 - y1) < 0.12 * (x2 - x1)
        ]
    )
    skew = median(degrees) if degrees else 0
    rot = cv2.getRotationMatrix2D((w / 2, h / 2), skew, 1)
    gray = cv2.warpAffine(gray, rot, (w, h), borderValue=255)
    inverse = cv2.invertAffineTransform(rot)

    def back(box):
        points = []
        for x in (box[0], box[2]):
            for y in (box[1], box[3]):
                a, b = (inverse @ [x * w, y * h, 1]) / [w, h]
                for _ in range(angle // 90):
                    a, b = 1 - b, a
                points.append((float(a), float(b)))
        xs, ys = zip(*points)
        return [max(0, min(xs)), max(0, min(ys)), min(1, max(xs)), min(1, max(ys))]

    if w < 1500:
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    # A light page containing dark title bands and alternating row fills.
    with tess.PyTessBaseAPI(path=path, lang="eng", psm=tess.PSM.SINGLE_BLOCK) as api:
        api.SetImage(Image.fromarray(gray))
        api.Recognize()
        it = api.GetIterator()
        words = []
        if it:
            for token in tess.iterate_level(it, tess.RIL.WORD):
                try:
                    s = token.GetUTF8Text(tess.RIL.WORD)
                    x, y, r, b = token.BoundingBox(tess.RIL.WORD)
                    if s and s.strip():
                        words.append(
                            (
                                x / gray.shape[1],
                                y / gray.shape[0],
                                r / gray.shape[1],
                                b / gray.shape[0],
                                s.strip(),
                                token.Confidence(tess.RIL.WORD),
                            )
                        )
                except (RuntimeError, TypeError):
                    continue
        # Re-read an ambiguous numeric state prefix in isolation. Retain the raw pass.
        raw = {}
        api.SetPageSegMode(tess.PSM.SINGLE_LINE)
        api.SetVariable("tessedit_char_whitelist", "0123456789")
        for i, (x, y, r, b, s, conf) in enumerate(words):
            if not re.fullmatch(r"[A-Z0-9]{15}", s) or s[:2].isdigit():
                continue
            if not any("gstin" in a[4].lower() for a in words if abs(y - a[1]) < 0.006):
                continue
            crop = original.crop(
                tuple(
                    round(v * z) + pad
                    for v, z, pad in zip(
                        back([x, y, x + (r - x) * 0.124, b]),
                        original.size * 2,
                        [-3, -3, 0, 3],
                    )
                )
            )
            crop = crop.rotate(angle, expand=True)
            api.SetImage(crop.resize((crop.width * 6, crop.height * 6)))
            digits = api.GetUTF8Text().strip()
            if re.fullmatch(r"\d{2}", digits) and api.MeanTextConf() >= 75:
                raw[digits + s[2:]] = s
                words[i] = (x, y, r, b, digits + s[2:], min(conf, api.MeanTextConf()))
        api.SetVariable("tessedit_char_whitelist", "")
        if words and min(a[1] for a in words) > 0.08:
            top = int((min(a[1] for a in words) - 0.005) * gray.shape[0])
            api.SetImage(Image.fromarray(gray[:top]))
            title = api.GetUTF8Text().strip()
            if title and api.MeanTextConf() > 60:
                words.append((0, 0, 1, top / gray.shape[0], title, api.MeanTextConf()))
        words, merged = split_quantity(words, gray, api)
    found = layout(words, "ocr", back)
    originals = {tuple(back(k)): value for k, value in merged.items()}
    del gray, it, api, detector
    rgb = np.asarray(original)
    for l in found:
        for word in l["words"]:
            if tuple(word["bbox"]) in originals:
                word["first_pass"] = originals[tuple(word["bbox"])]
            if word["text"] in raw:
                word["first_pass"] = raw[word["text"]]
        x, y, r, b = [max(0, int(z * q)) for z, q in zip(l["bbox"], original.size * 2)]
        region = rgb[y:b, x:r]
        if (
            region.size
            and (
                (cv2.subtract(region[:, :, 2], region[:, :, 0]) > 52)
                & (region[:, :, 0] < 160)
            ).mean()
            > 0.004
        ):
            l["method"] = "handwritten"
    del rgb
    if found:
        del region
    flags = []
    note = ink_note(native or image)
    if note and not angle:
        found = [
            l
            for l in found
            if not (
                l["method"] == "handwritten"
                and l["bbox"][1] < note["bbox"][3]
                and l["bbox"][3] > note["bbox"][1]
            )
        ]
        found.append(note)
        found.sort(key=lambda l: l["bbox"][1])
    if not angle:
        if os.name == "posix":
            import ctypes

            trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
            if trim:
                trim(0)
        from .ink import refine

        refine(native or original, found, flags, native is not None)
    visual = provider().inspect(image)
    if len(found) < 3 and visual.printed:
        found = [line(s, "vision") for s in visual.printed if s.strip()]
    if any("cells" in entry for entry in found):
        visual.handwritten = []
    if visual.handwritten:
        found = [l for l in found if l["method"] != "handwritten"]
    for item in visual.handwritten:
        if item.strip():
            found.append(line(item, "handwritten"))
    for item in visual.unclear:
        flags.append(line(item, "review", [0, 0, 1, 1]))
    flags.extend(
        item
        for item in found
        if item["confidence"] is not None
        and (
            item["confidence"] < 65
            or item["method"] == "handwritten"
            and item["confidence"] < 90
        )
    )
    if not found and original.convert("L").getextrema()[0] < 220 and flags:
        found = [line("Unresolved image region", "review", [0, 0, 1, 1])]
    return found, flags, angle, skew


def digital_tables(page):
    """Group consecutive aligned text runs without rasterizing selectable PDFs."""
    w, h = page.rect.width, page.rect.height
    tables = []
    group = []

    def flush():
        if len(group) < 3:
            return
        cells = [cell for row in group for cell in row]
        tables.append(
            dict(
                rows=[[cell[4] for cell in row] for row in group],
                bbox=[
                    min(c[0] for c in cells),
                    min(c[1] for c in cells),
                    max(c[2] for c in cells),
                    max(c[3] for c in cells),
                ],
            )
        )

    runs = []
    for block in page.get_text(
        "dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    )["blocks"]:
        for run in block.get("lines", []):
            if abs(run["dir"][1]) > 0.015:
                continue
            x, y, r, b = run["bbox"]
            value = "".join(span["text"] for span in run["spans"]).strip()
            if value:
                runs.append((x / w, y / h, r / w, b / h, value))
    for row in rows(runs):
        if group and (
            len(row) != len(group[0])
            or any(
                abs(a[0] - b[0]) > 0.008 and abs(a[2] - b[2]) > 0.008
                for a, b in zip(group[0], row)
            )
            or row[0][1] - group[-1][0][3] > 3 * (row[0][3] - row[0][1])
        ):
            flush()
            group = []
        if len(row) >= 2:
            group.append(row)
    flush()
    if not tables:
        # Geometric fallback for ruled grids. Layout inference loads a
        # separate neural model per page and is unsuitable on small hosts.
        for t in page.find_tables(use_layout=False).tables:
            tables.append(
                dict(rows=t.extract(), bbox=[v / z for v, z in zip(t.bbox, (w, h) * 2)])
            )
    return tables


def read_pages(data, mime):
    pages = []

    def append(lines, flags=None, angle=0, skew=0):
        pages.append(
            dict(
                page=len(pages) + 1,
                lines=lines,
                transcription="\n".join(l["text"] for l in lines),
                review=flags or [],
                rotation=angle,
                skew=skew,
            )
        )

    if mime != "application/pdf":
        try:
            image = Image.open(BytesIO(data))
            if image.width * image.height > MAX_PIXELS:
                raise InvalidFile("Image too large")
            image.load()
        except (OSError, ValueError):
            raise InvalidFile("Unreadable image") from None
        append(*scanned(image))
    else:
        if b"%%EOF" not in data[-4096:]:
            raise InvalidFile("Truncated PDF: end marker missing")
        try:
            pdf = fitz.open(stream=data, filetype="pdf")
        except Exception:
            raise InvalidFile("Unreadable PDF") from None
        with pdf:
            if pdf.is_repaired or pdf.needs_pass or not 1 <= len(pdf) <= MAX_PAGES:
                raise InvalidFile("Damaged, locked, empty or over 100 pages")
            for page in pdf:
                lines = digital(page)
                content = " ".join(x["text"] for x in lines)
                area = page.rect.get_area()
                if area <= 0:
                    raise InvalidFile("Invalid page dimensions")
                images = page.get_image_info()
                large = any(
                    fitz.Rect(i["bbox"]).get_area() > 0.12 * area for i in images
                )
                if (
                    len(re.findall(r"\w", content)) >= 30
                    and content.count("\ufffd") < 3
                    and not large
                ):
                    append(lines)
                    if not page.rotation and page.get_drawings():
                        pages[-1]["tables"] = digital_tables(page)
                else:
                    factor = min(3, 2300 / max(page.rect.width, page.rect.height))
                    pix = page.get_pixmap(
                        matrix=fitz.Matrix(factor, factor),
                        colorspace=fitz.csRGB,
                        alpha=False,
                    )
                    native = None
                    if (
                        len(images) == 1
                        and not page.rotation
                        and fitz.Rect(images[0]["bbox"]) == page.rect
                        and images[0]["width"] * images[0]["height"] < 5000000
                    ):
                        image_ref = page.get_image_info(xrefs=True)[0].get("xref")
                        if image_ref:
                            native = Image.open(
                                BytesIO(pdf.extract_image(image_ref)["image"])
                            ).convert("RGB")
                    raster = Image.frombytes(
                        "RGB", (pix.width, pix.height), pix.samples_mv
                    )
                    del pix
                    scan, flags, angle, skew = scanned(raster, native)
                    del raster, native
                    if large and len(content) > 80:
                        scan = [l for l in scan if l["text"] not in content]
                        scan = lines + scan
                    append(scan or lines, flags, angle, skew)
            if pdf.is_repaired:
                raise InvalidFile("Damaged PDF required repair")
    if not any(
        l["method"] != "review" and re.search(r"\w", l["text"])
        for p in pages
        for l in p["lines"]
    ):
        raise InvalidFile("No readable text found")
    return pages
