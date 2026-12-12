"""Private first-page raster worker. Reads a verified/staged file through stdin."""
import ctypes
from ctypes import wintypes
from contextlib import closing
import io
import json
import sys

MAX_PDF = 25 * 1024 * 1024
MAX_SIDE = 1000


def native_positions(page, text):
    """Use unique text matches and PDFium's own page-to-device transform."""
    import pypdfium2.raw as raw

    width, height = page.get_size()
    if not 0 < width <= 20000 or not 0 < height <= 20000:
        return []
    scale = 10000 / max(width, height)
    width, height = max(1, round(width * scale)), max(1, round(height * scale))
    textpage = page.get_textpage()
    positions = []
    try:
        for line in text.splitlines()[:512]:
            line = line.strip()
            box = None
            if 4 <= len(line) <= 240:
                search = textpage.search(line, match_case=True)
                try:
                    hit = search.get_next()
                    unique = hit is not None and search.get_next() is None
                finally:
                    search.close()
                if unique:
                    start, length = hit
                    bounds = [textpage.get_charbox(index) for index in range(start, start + length)]
                    left, bottom, right, top = zip(*bounds)
                    corners = []
                    for x in (min(left), max(right)):
                        for y in (min(bottom), max(top)):
                            device_x, device_y = ctypes.c_int(), ctypes.c_int()
                            if raw.FPDF_PageToDevice(page, 0, 0, width, height, 0, x, y,
                                                      ctypes.byref(device_x), ctypes.byref(device_y)):
                                corners.append((device_x.value / width, device_y.value / height))
                    if len(corners) == 4:
                        xs, ys = zip(*corners)
                        rectangle = min(xs), min(ys), max(xs), max(ys)
                        if all(0 <= value <= 1 for value in rectangle) and rectangle[0] < rectangle[2] and rectangle[1] < rectangle[3]:
                            box = tuple(round(value, 6) for value in rectangle)
            positions.append(box)
    finally:
        textpage.close()
    return positions


def wait_for_job(name: str):
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.OpenEventW.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    gate = kernel.OpenEventW(0x00100000, False, name)
    if not gate:
        raise ValueError
    try:
        if kernel.WaitForSingleObject(gate, 10000) != 0:
            raise ValueError
    finally:
        kernel.CloseHandle(gate)


def main():
    wait_for_job(sys.argv[3])
    mode = sys.argv[1]
    sys.path.insert(0, sys.argv[2])
    if mode in {"validate", "ocr-text"}:
        from pypdf import PdfReader
        data = sys.stdin.buffer.read(MAX_PDF + 1)
        if len(data) > MAX_PDF:
            raise ValueError
        pdf = PdfReader(io.BytesIO(data), strict=True)
        if pdf.is_encrypted and mode == "ocr-text":
            print(json.dumps("protected"))
            return
        limit = int(sys.argv[4]) if mode == "ocr-text" else 100
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= limit:
            raise ValueError
        if mode == "ocr-text":
            import pypdfium2 as pdfium
            entries = []
            with closing(pdfium.PdfDocument(data)) as visual:
                for index, page in enumerate(pdf.pages):
                    text = page.extract_text()[:16000]
                    with closing(visual[index]) as source_page:
                        try:
                            boxes = native_positions(source_page, text)
                        except (ValueError, pdfium.PdfiumError):
                            boxes = []
                    entries.append({"text": text, "boxes": boxes,
                                    "layout": page.extract_text(extraction_mode="layout")[:10000]})
            print(json.dumps(entries))
    elif mode in {"preview", "ocr-raster"}:
        import pypdfium2 as pdfium
        data = sys.stdin.buffer.read(MAX_PDF+1)
        if len(data) > MAX_PDF:
            raise ValueError
        pdf = pdfium.PdfDocument(data)
        try:
            if not 1 <= len(pdf) <= 100:
                raise ValueError
            page = pdf[int(sys.argv[4])]
            try:
                width, height = page.get_size()
                if not 0 < width <= 20000 or not 0 < height <= 20000:
                    raise ValueError
                side = 1800 if mode == "ocr-raster" else MAX_SIDE
                scale = min(3 if mode == "ocr-raster" else 1.5, side / max(width, height))
                raster = page.render(scale=scale, draw_annots=False)
                try:
                    image = raster.to_pil().convert("RGB")
                    image.save(sys.stdout.buffer, format="PNG")
                finally:
                    raster.close()
            finally:
                page.close()
        finally:
            pdf.close()
    else:
        raise ValueError


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(1) from None
