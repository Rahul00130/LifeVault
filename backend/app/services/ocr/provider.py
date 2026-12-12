"""Private page recognition. Native PDF parsing stays inside the PDF worker."""
from dataclasses import dataclass
from io import BytesIO
import json
import re
import subprocess
from typing import Protocol
from time import monotonic

from PIL import Image, ImageOps

from app.services.documents.pdf import process_pdf, run_private_worker


class OCRFailure(ValueError):
    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    method: str
    quality: str | None = None
    confidence: int | None = None
    boxes: tuple[tuple[int, int, int, int] | None, ...] = ()
    source_boxes: tuple[tuple[float, float, float, float] | None, ...] = ()
    warnings: tuple[str, ...] = ()
    layout: str = ""
    word_evidence: tuple[dict, ...] = ()


@dataclass(frozen=True)
class Recognition:
    text: str
    confidence: int | None
    boxes: tuple[tuple[int, int, int, int] | None, ...]
    layout: str = ""
    word_evidence: tuple[dict, ...] = ()


def positioned_layout(words):
    rows = []
    for left, top, width, height, word in sorted(words, key=lambda item: item[1] + item[3] / 2):
        center = top + height / 2
        if not rows or abs(center - rows[-1][0]) > max(4, height * .4):
            rows.append((center, []))
        rows[-1][1].append((left, width, word))
    layout = []
    for _, row in rows:
        parts = []
        right = 0
        for left, width, word in sorted(row):
            if parts:
                gap = left - right
                parts.append("  " if gap > max(12, 2 * width / len(word)) else " ")
            parts.append(word)
            right = left + width
        layout.append("".join(parts))
    return "\n".join(layout)[:10000]


class RecognitionProvider(Protocol):
    def read(self, png: bytes, language: str) -> Recognition: ...


def preprocess(data: bytes) -> tuple[bytes, str]:
    png, quality, _, _ = prepare_image(data)
    return png, quality


def prepare_image(data: bytes):
    import cv2
    import numpy as np

    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in {"PNG", "JPEG", "WEBP"} or image.width * image.height > 16_000_000:
                raise OCRFailure("image_dimensions")
            if getattr(image, "n_frames", 1) != 1:
                raise OCRFailure("image_multiple_frames")
            image = ImageOps.exif_transpose(image).convert("L")
            original_size = image.size
            image.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
            pixels = np.asarray(image)
    except (OSError, Image.DecompressionBombError) as exc:
        raise OCRFailure("image_invalid") from exc
    if min(pixels.shape) < 24:
        raise OCRFailure("image_dimensions")
    contrast = float(np.percentile(pixels, 95) - np.percentile(pixels, 5))
    blur = float(cv2.Laplacian(pixels, cv2.CV_64F).var())
    warnings = []
    if blur < 45:
        warnings.append("blur")
    if contrast < 45:
        warnings.append("low_contrast")
    if min(original_size) < 500:
        warnings.append("low_resolution")
    quality = "low" if blur < 45 or contrast < 45 else "normal"
    cleaned = cv2.medianBlur(pixels, 3)
    background = cv2.GaussianBlur(cleaned, (0, 0), 15)
    inverse = None
    if contrast < 80:
        cleaned = cv2.createCLAHE(clipLimit=2, tileGridSize=(8, 8)).apply(cleaned)
    if np.percentile(background, 90) - np.percentile(background, 10) > 35:
        warnings.append("uneven_lighting")
        cleaned = cv2.adaptiveThreshold(cleaned, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 35, 12)
    lines = cv2.HoughLinesP(cv2.Canny(cleaned, 60, 160), 1, np.pi / 180, 55,
                           minLineLength=max(30, cleaned.shape[1] // 6), maxLineGap=12)
    if lines is not None:
        angles = [float(np.degrees(np.arctan((y2-y1)/(x2-x1))))
                  for x1, y1, x2, y2 in lines.reshape(-1, 4) if x2 != x1]
        if len(angles) >= 4 and 12 < abs(float(np.median(angles))) < 45:
            warnings.append("excessive_skew")
        angles = [angle for angle in angles if abs(angle) <= 12]
        if len(angles) >= 4 and np.std(angles) < 2.5 and 0.7 < abs(angle := float(np.median(angles))):
            height, width = cleaned.shape
            matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
            inverse = cv2.invertAffineTransform(matrix)
            cleaned = cv2.warpAffine(cleaned, matrix, (width, height), borderValue=255)
    if blur < 45 and contrast >= 80:
        cleaned = cv2.addWeighted(cleaned, 1.3, cv2.GaussianBlur(cleaned, (0, 0), 1.2), -0.3, 0)
    ok, png = cv2.imencode(".png", cleaned)
    if not ok:
        raise OCRFailure("image_invalid")
    def locate(box):
        if box is None:
            return None
        left, top, right, bottom = box
        width, height = cleaned.shape[1], cleaned.shape[0]
        corners = [(left, top), (right, top), (right, bottom), (left, bottom)]
        if inverse is not None:
            corners = [inverse @ (x, y, 1) for x, y in corners]
        xs, ys = zip(*corners)
        bounds = (min(xs) / width, min(ys) / height, max(xs) / width, max(ys) / height)
        return tuple(round(float(value), 6) for value in bounds) if all(0 <= value <= 1 for value in bounds) else None

    return png.tobytes(), quality, locate, tuple(warnings)


class Tesseract:
    def __init__(self, executable, tessdata):
        self.executable = executable
        self.tessdata = tessdata

    def _call(self, args, data=None, *, timeout):
        if not self.executable or not self.executable.is_file():
            raise OCRFailure("tesseract_unavailable")
        language_path = ["--tessdata-dir", str(self.tessdata)] if self.tessdata else []
        args = [*args, *language_path]
        try:
            result = run_private_worker("ocr_worker.py", ["recognize", str(self.executable), *args],
                                        input_bytes=data, processes=2, memory_mib=384,
                                        timeout=timeout, output_limit=800_000)
        except subprocess.TimeoutExpired as exc:
            raise OCRFailure("tesseract_timeout", retryable=True) from exc
        except (OSError, AttributeError) as exc:
            raise OCRFailure("tesseract_unavailable") from exc
        except ValueError as exc:
            raise OCRFailure("tesseract_failed") from exc
        return result.decode("utf-8", errors="replace")

    def languages(self):
        return sorted(set(self._call(["--list-langs"], timeout=8).splitlines()) & {"eng", "hin"})

    def read(self, png, language):
        if language not in {"eng", "hin", "eng+hin"}:
            raise OCRFailure("language_unsupported")
        tsv = self._call(["stdin", "stdout", "-l", language, "--psm", "3",
                          "-c", "tessedit_create_tsv=1"], png, timeout=18)
        if not tsv.lstrip("\ufeff").startswith("level\t"):
            raise OCRFailure("tesseract_output_invalid")
        lines = {}
        bounds = {}
        scores = []
        words = []
        word_evidence = []
        for row in tsv.splitlines()[1:]:
            columns = row.split("\t", 11)
            if len(columns) != 12 or columns[0] != "5" or not columns[11].strip():
                continue
            identity = tuple(columns[1:5])
            lines.setdefault(identity, []).append(columns[11])
            score = min(100, float(columns[10])) if re.fullmatch(r"\d{1,3}(?:\.\d+)?", columns[10]) else None
            if all(value.isdecimal() for value in columns[6:10]):
                left, top, width, height = map(int, columns[6:10])
                if 0 < width <= 1800 and 0 < height <= 1800 and left + width <= 1800 and top + height <= 1800:
                    if len(words) < 2000:
                        words.append((left, top, width, height, columns[11]))
                    right, bottom = left + width, top + height
                    if len(word_evidence) < 120 and all(value.isdecimal() for value in columns[1:6]):
                        word_evidence.append({
                            "page": int(columns[1]), "block": int(columns[2]), "paragraph": int(columns[3]),
                            "line": int(columns[4]), "word": int(columns[5]), "text": columns[11][:80],
                            "confidence": score, "box": (left, top, right, bottom),
                        })
                    if identity in bounds:
                        x1, y1, x2, y2 = bounds[identity]
                        left, top, right, bottom = min(left, x1), min(top, y1), max(right, x2), max(bottom, y2)
                    bounds[identity] = left, top, right, bottom
            if score is not None:
                scores.append(score)
        ordered = list(lines.items())[:512]
        text = "\n".join(" ".join(words) for _, words in ordered)[:16000]
        count = len(text.splitlines())
        return Recognition(text, round(sum(scores) / len(scores)) if scores else None,
                           tuple(bounds.get(key) for key, _ in ordered[:count]), positioned_layout(words),
                           tuple(word_evidence))


def pages(source, mime: str, provider: RecognitionProvider, language: str, limit: int, progress):
    deadline = monotonic() + 150
    if mime == "application/pdf":
        try:
            native = json.loads(process_pdf(source, "ocr-text", limit))
        except subprocess.TimeoutExpired as exc:
            raise OCRFailure("pdf_timeout", retryable=True) from exc
        except (ValueError, OSError) as exc:
            raise OCRFailure("pdf_invalid_or_page_limit") from exc
        if native == "protected":
            raise OCRFailure("pdf_password_protected")
    elif mime in {"image/jpeg", "image/png", "image/webp"}:
        native = [{"text": "", "layout": ""}]
    else:
        raise OCRFailure("format_unsupported")
    progress(0, len(native))
    results = []
    for index, entry in enumerate(native):
        text = entry["text"]
        if monotonic() >= deadline:
            raise OCRFailure("recognition_deadline")
        if sum(character.isalnum() for character in text) >= 24:
            page = Page(index + 1, text, "native", source_boxes=tuple(entry["boxes"]), layout=entry["layout"])
        else:
            try:
                data = process_pdf(source, "ocr-raster", index) if mime == "application/pdf" else source.read(25 * 1024**2 + 1)
            except subprocess.TimeoutExpired as exc:
                raise OCRFailure("pdf_timeout", retryable=True) from exc
            except (OSError, ValueError) as exc:
                raise OCRFailure("pdf_raster_failed") from exc
            if len(data) > 25 * 1024**2:
                raise OCRFailure("image_too_large")
            image, quality, locate, warnings = prepare_image(data)
            scanned = provider.read(image, language)
            if scanned.text:
                source_boxes = tuple(locate(box) for box in scanned.boxes)
                if any(box and (box[0] < .015 or box[1] < .015 or box[2] > .985 or box[3] > .985)
                       for box in source_boxes):
                    warnings += ("text_near_edge",)
                if scanned.confidence is not None and scanned.confidence < 50:
                    warnings += ("unreadable_regions",)
                evidence = tuple({**word, "page": index + 1, "source_box": locate(word["box"])}
                                 for word in scanned.word_evidence)
                page = Page(index + 1, scanned.text, "tesseract", quality, scanned.confidence, scanned.boxes,
                            source_boxes, warnings, scanned.layout, evidence)
            elif text.strip():
                page = Page(index + 1, text, "native", quality)
            else:
                page = Page(index + 1, "", "tesseract", quality, scanned.confidence, warnings=warnings + ("unreadable_regions",))
        results.append(page)
        progress(index + 1, len(native))
    if not any(page.text.strip() for page in results):
        raise OCRFailure("no_text_recognized")
    return results
