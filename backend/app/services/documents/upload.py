"""Bounded multipart parsing and local malware scanning for the vault."""
import asyncio
import codecs
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import Enum
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import BinaryIO, Protocol
from threading import BoundedSemaphore
from time import time
from zipfile import BadZipFile, ZipFile

import anyio
from PIL import Image, ImageOps
from .pdf import process_pdf
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header

from app.services.auth.store import AuthError
from app.services.encryption.keys import private_directory

UPLOAD_SLOTS = anyio.CapacityLimiter(2)
META_LIMIT = 16384
FORM_OVERHEAD = 32768
IMAGE_PIXELS = 16_000_000
CLAMAV_SCAN_SLOTS = BoundedSemaphore(1)


class Verdict(Enum):
    CLEAN = "clean"
    DETECTED = "detected"
    ERROR = "error"
    BUSY = "busy"
    UNAVAILABLE = "unavailable"


class Scanner(Protocol):
    def scan(self, path: Path) -> Verdict: ...


class ClamAV:
    def __init__(self, executable: Path | None, database: Path | None = None):
        self.executable = executable
        self.database = database

    def configured(self) -> bool:
        try:
            return (
                self.executable is not None and self.executable.is_file()
                and self.database is not None and self.database.is_dir()
                and all(any((self.database / (base + ext)).is_file() for ext in (".cvd", ".cld"))
                        for base in ("main", "daily"))
            )
        except OSError:
            return False

    def signatures_current(self) -> bool:
        if not self.configured() or self.database is None:
            return False
        builds = []
        for extension in (".cvd", ".cld"):
            try:
                with (self.database / ("daily" + extension)).open("rb") as database:
                    header = database.read(512).rstrip(b" \0\r\n").split(b":")
                if len(header) == 9 and header[0] == b"ClamAV-VDB" and header[-1].isdigit():
                    builds.append(int(header[-1]))
            except OSError:
                continue
        now = time()
        return any(-300 <= now - build <= 2 * 86400 for build in builds)

    def scan(self, path: Path) -> Verdict:
        if not self.configured():
            return Verdict.UNAVAILABLE
        if not CLAMAV_SCAN_SLOTS.acquire(blocking=False):
            return Verdict.BUSY
        try:
            result = subprocess.run(
                [str(self.executable), "--no-summary", "--alert-exceeds-max=yes",
                 "--official-db-only=yes", "--fail-if-cvd-older-than=2", "--database=" + str(self.database),
                 "--max-scansize=256M", "--max-filesize=100M", "--max-recursion=8",
                 "--max-files=10000", "--", str(path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=75, check=False, creationflags=0x08000000 if os.name == "nt" else 0,
            )
        except FileNotFoundError:
            return Verdict.UNAVAILABLE
        except (OSError, subprocess.TimeoutExpired):
            return Verdict.ERROR
        finally:
            CLAMAV_SCAN_SLOTS.release()
        return {0: Verdict.CLEAN, 1: Verdict.DETECTED}.get(result.returncode, Verdict.ERROR)


class SyntheticScanner:
    """Explicit isolated-test scanner. Normal upload configuration never reaches this class."""
    def scan(self, path: Path) -> Verdict:
        with path.open("rb") as source:
            return Verdict.DETECTED if source.read(28).startswith(b"LifeVault synthetic reject") else Verdict.CLEAN


@dataclass
class Uploaded:
    path: Path
    file: BinaryIO
    filename: str = ""
    size: int = 0
    metadata: bytes = b""


def clean_name(name: str) -> str:
    if (not 1 <= len(name) <= 180 or name[0] in ". " or name[-1] in ". "
            or any(not c.isprintable() or c in '/\\:<>"|?*' for c in name)):
        raise AuthError(422, "invalid_filename")
    return name


class Form:
    def __init__(self, target: Uploaded, max_size: int):
        self.target, self.max_size = target, max_size
        self.headers = {}
        self.header_name = bytearray()
        self.header_value = bytearray()
        self.name = b""
        self.seen = set()
        self.finished = False

    def part(self):
        self.headers.clear()
        self.name = b""

    def append_header(self, attr, data, start, end):
        field = getattr(self, attr)
        if len(field) + end - start > 4096:
            raise AuthError(400, "invalid_upload_form")
        field.extend(data[start:end])

    def header(self):
        key = bytes(self.header_name).lower()
        if key in self.headers or len(self.headers) >= 10:
            raise AuthError(400, "invalid_upload_form")
        self.headers[key] = bytes(self.header_value)
        self.header_name.clear()
        self.header_value.clear()

    def inspect_part(self):
        disposition, options = parse_options_header(self.headers.get(b"content-disposition", b""))
        self.name = options.get(b"name")
        if disposition != b"form-data" or self.name not in {b"file", b"metadata"} or self.name in self.seen:
            raise AuthError(400, "invalid_upload_form")
        self.seen.add(self.name)
        if self.name == b"file":
            try:
                self.target.filename = clean_name(options.get(b"filename", b"").decode("utf-8"))
            except UnicodeError:
                raise AuthError(422, "invalid_filename") from None
        elif b"filename" in options:
            raise AuthError(400, "invalid_upload_form")

    def data(self, data, start, end):
        if self.name == b"file":
            self.target.size += end - start
            if self.target.size > self.max_size:
                raise AuthError(413, "file_too_large")
            self.target.file.write(data[start:end])
        else:
            if len(self.target.metadata) + end - start > META_LIMIT:
                raise AuthError(413, "metadata_too_large")
            self.target.metadata += data[start:end]

    def finish(self):
        self.finished = True

    def parser(self, boundary):
        return MultipartParser(boundary, {
            "on_part_begin": self.part, "on_header_end": self.header,
            "on_headers_finished": self.inspect_part, "on_part_data": self.data,
            "on_header_field": lambda d, s, e: self.append_header("header_name", d, s, e),
            "on_header_value": lambda d, s, e: self.append_header("header_value", d, s, e),
            "on_end": self.finish,
        })


@asynccontextmanager
async def receive(request, directory: Path, max_size: int):
    kind, options = parse_options_header(request.headers.get("Content-Type", ""))
    boundary = options.get(b"boundary", b"")
    if kind != b"multipart/form-data" or not re.fullmatch(rb"[A-Za-z0-9'()+_,./:=?-]{1,70}", boundary):
        raise AuthError(415, "expected_multipart")
    raw_length = request.headers.get("Content-Length")
    if raw_length and (not raw_length.isascii() or not raw_length.isdecimal() or len(raw_length) > 12):
        raise AuthError(400, "invalid_upload_form")
    if raw_length and int(raw_length) > max_size + FORM_OVERHEAD:
        raise AuthError(413, "file_too_large")
    try:
        UPLOAD_SLOTS.acquire_nowait()
    except anyio.WouldBlock:
        raise AuthError(429, "uploads_busy", 5) from None
    staged = None
    try:
        await anyio.to_thread.run_sync(private_directory, directory)
        descriptor, path = tempfile.mkstemp(prefix="upload-", suffix=".stage", dir=directory)
        staged = Path(path)
        with os.fdopen(descriptor, "w+b") as target:
            uploaded = Uploaded(staged, target)
            form = Form(uploaded, max_size)
            parser = form.parser(boundary)
            received = 0
            try:
                async with asyncio.timeout(120):
                    async for block in request.stream():
                        received += len(block)
                        if received > max_size + FORM_OVERHEAD:
                            raise AuthError(413, "file_too_large")
                        for offset in range(0, len(block), 256 * 1024):
                            await anyio.to_thread.run_sync(parser.write, block[offset:offset+256*1024])
                    parser.finalize()
            except MultipartParseError:
                raise AuthError(400, "invalid_upload_form") from None
            except TimeoutError:
                raise AuthError(408, "upload_timeout") from None
            if not form.finished or not uploaded.size or form.seen != {b"file", b"metadata"}:
                raise AuthError(400, "invalid_upload_form")
            target.flush()
            target.seek(0)
            yield uploaded
    finally:
        try:
            if staged is not None:
                staged.unlink(missing_ok=True)
        finally:
            UPLOAD_SLOTS.release()


OFFICE = {
    ".docx": ("word/document.xml", "wordprocessingml.document"),
    ".xlsx": ("xl/workbook.xml", "spreadsheetml.sheet"),
    ".pptx": ("ppt/presentation.xml", "presentationml.presentation"),
}
IMAGES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def office_format(source, extension):
    expected, media = OFFICE[extension]
    with ZipFile(source) as archive:
        members = archive.infolist()
        names = {m.filename for m in members}
        if (len(members) > 1500 or len(names) != len(members)
                or not {expected, "[Content_Types].xml", "_rels/.rels"} <= names
                or sum(m.file_size for m in members) > 125 * 1024 * 1024):
            raise ValueError("Unsafe Office container")
        for member in members:
            name = member.filename.lower()
            if (name.startswith("/") or ":" in name or "\\" in name or ".." in name.split("/")
                    or name.endswith(("vbaproject.bin", ".exe", ".dll", ".js", ".vbs"))
                    or "/embeddings/" in name or member.flag_bits & 1
                    or member.file_size > max(1024 * 1024, member.compress_size * 200)):
                raise ValueError("Unsafe Office member")
        manifest = archive.getinfo("[Content_Types].xml")
        if manifest.file_size > 65536:
            raise ValueError("Oversized Office manifest")
        types = archive.read(manifest).lower()
        if b"macroenabled" in types or b"vbaproject" in types or media.encode() + b".main+xml" not in types:
            raise ValueError("Unsafe Office content type")
    return "application/vnd.openxmlformats-officedocument." + media


def inspect_format(source, filename: str, size: int) -> str:
    extension = Path(filename).suffix.lower()
    try:
        header = source.read(64)
        source.seek(0)
        if extension in IMAGES:
            with Image.open(source, formats=[IMAGES[extension]]) as image:
                if image.width * image.height > IMAGE_PIXELS or getattr(image, "is_animated", False):
                    raise ValueError("Unsupported image dimensions")
                image.verify()
            return "image/" + IMAGES[extension].lower()
        if extension == ".pdf" and header.startswith(b"%PDF-") and size <= 25 * 1024 * 1024:
            process_pdf(source, "validate")
            return "application/pdf"
        if extension in OFFICE and header.startswith(b"PK\x03\x04"):
            return office_format(source, extension)
        if extension == ".txt":
            decoder = codecs.getincrementaldecoder("utf-8-sig")()
            probe = header.lstrip().lower()
            if b"<" in probe or probe.startswith((b"#!", b"mz", b"%pdf", b"pk\x03\x04")):
                raise ValueError("Unexpected text format")
            while block := source.read(256 * 1024):
                if any(byte < 32 and byte not in {9, 10, 13} for byte in block):
                    raise ValueError("Binary data in text")
                decoder.decode(block)
            decoder.decode(b"", final=True)
            return "text/plain"
    except Exception:
        raise AuthError(415, "unsupported_or_invalid_file") from None
    finally:
        source.seek(0)
    raise AuthError(415, "unsupported_or_invalid_file")


def image_preview(source) -> bytes:
    try:
        with Image.open(source, formats=list(set(IMAGES.values()))) as image:
            if image.width * image.height > IMAGE_PIXELS or getattr(image, "is_animated", False):
                raise ValueError
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1200, 1200))
            result = io.BytesIO()
            image.convert("RGB").save(result, format="PNG")
            return result.getvalue()
    except Exception:
        raise AuthError(415, "preview_unavailable") from None
