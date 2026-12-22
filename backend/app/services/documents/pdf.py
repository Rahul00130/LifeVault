"""Run PDF parsing and rasterization with Windows Job Object resource bounds."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from uuid import uuid4


class BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD),
    ]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", BasicLimits), ("io_counters", ctypes.c_uint64 * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t),
    ]


def process_pdf(source, mode: str, argument: int = 0) -> bytes:
    if os.name != "nt" or mode not in {"validate", "preview", "ocr-text", "ocr-raster", "page-count"}:
        raise ValueError("PDF worker is unavailable")
    source.seek(0)
    source.flush()
    return run_private_worker("pdf_worker.py", [mode, str(argument)], source=source)


def redact_pdf(source, plan):
    source.seek(0)
    data = source.read(25 * 1024**2 + 1)
    if len(data) > 25 * 1024**2:
        raise ValueError("PDF exceeds input limit")
    return run_private_worker(
        "pdf_worker.py", ["redact"], input_bytes=plan.model_dump_json().encode() + b"\n" + data,
        memory_mib=512, timeout=90, cpu_seconds=60, output_limit=96 * 1024**2,
    )


def run_private_worker(worker, arguments, *, source=subprocess.PIPE, input_bytes=None,
                       processes=1, memory_mib=256, timeout=12, output_limit=5 * 1024**2,
                       measure_peak_bytes=None, cpu_seconds=8):
    if os.name != "nt":
        raise ValueError("Windows process limits are unavailable")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ValueError("PDF resource limits are unavailable")
    gate_name = "Local\\LifeVaultPdf_" + uuid4().hex
    gate = kernel.CreateEventW(None, True, False, gate_name)
    try:
        if not gate:
            raise ValueError("PDF worker start gate is unavailable")
        limits = ExtendedLimits()
        # Kill on close, one process, memory ceiling and CPU time ceiling.
        limits.basic.flags = 0x2000 | 0x8 | 0x100 | 0x2
        limits.basic.active_process_limit = processes
        limits.process_memory = memory_mib * 1024 * 1024
        limits.basic.process_time = cpu_seconds * 10_000_000
        if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ValueError("PDF resource limits are unavailable")
        env = {name: value for name in ("SystemRoot", "WINDIR", "TEMP", "TMP") if (value := os.environ.get(name))}
        with subprocess.Popen(
            [sys._base_executable, "-I", "-S", str(Path(__file__).with_name(worker)), arguments[0],
             sysconfig.get_path("purelib"), gate_name, *arguments[1:]],
            stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
            creationflags=0x08000000,
        ) as child:
            handle = kernel.OpenProcess(0x101, False, child.pid)
            try:
                if not handle or not kernel.AssignProcessToJobObject(job, handle):
                    raise ValueError("PDF worker could not enter the resource boundary")
                if not kernel.SetEvent(gate):
                    raise ValueError("PDF worker start gate failed")
                data, _ = child.communicate(input=input_bytes, timeout=timeout)
                if child.returncode or len(data) > output_limit:
                    raise ValueError("PDF worker rejected the file")
                if measure_peak_bytes is not None:
                    kernel.QueryInformationJobObject.argtypes = [
                        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                    ]
                    statistics = ExtendedLimits()
                    if kernel.QueryInformationJobObject(job, 9, ctypes.byref(statistics),
                                                        ctypes.sizeof(statistics), None):
                        measure_peak_bytes(statistics.peak_job)
                return data
            except BaseException:
                kernel.TerminateJobObject(job, 1)
                if child.poll() is None:
                    child.kill()
                child.wait()
                raise
            finally:
                if handle:
                    kernel.CloseHandle(handle)
    finally:
        if gate:
            kernel.CloseHandle(gate)
        kernel.CloseHandle(job)
