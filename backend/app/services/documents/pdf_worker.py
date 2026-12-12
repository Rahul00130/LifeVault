"""Private first-page raster worker. Reads a verified/staged file through stdin."""
import ctypes
from ctypes import wintypes
import io
import sys

MAX_PDF = 25 * 1024 * 1024
MAX_SIDE = 1000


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
    if mode == "validate":
        from pypdf import PdfReader
        data = sys.stdin.buffer.read(MAX_PDF + 1)
        if len(data) > MAX_PDF:
            raise ValueError
        pdf = PdfReader(io.BytesIO(data), strict=True)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 100:
            raise ValueError
    elif mode == "preview":
        import pypdfium2 as pdfium
        data = sys.stdin.buffer.read(MAX_PDF+1)
        if len(data) > MAX_PDF:
            raise ValueError
        pdf = pdfium.PdfDocument(data)
        try:
            if not 1 <= len(pdf) <= 100:
                raise ValueError
            page = pdf[0]
            try:
                width, height = page.get_size()
                if not 0 < width <= 20000 or not 0 < height <= 20000:
                    raise ValueError
                scale = min(1.5, MAX_SIDE / max(width, height))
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
