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


def process_pdf(source, mode: str) -> bytes:
    if os.name != "nt" or mode not in {"validate", "preview"}:
        raise ValueError("PDF worker is unavailable")
    source.seek(0)
    source.flush()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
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
        limits.basic.active_process_limit = 1
        limits.process_memory = 256 * 1024 * 1024
        limits.basic.process_time = 8 * 10_000_000
        if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ValueError("PDF resource limits are unavailable")
        env = {name: value for name in ("SystemRoot", "WINDIR", "TEMP", "TMP") if (value := os.environ.get(name))}
        with subprocess.Popen(
            [sys._base_executable, "-I", "-S", str(Path(__file__).with_name("pdf_worker.py")), mode,
             sysconfig.get_path("purelib"), gate_name],
            stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
            creationflags=0x08000000,
        ) as child:
            handle = kernel.OpenProcess(0x101, False, child.pid)
            try:
                if not handle or not kernel.AssignProcessToJobObject(job, handle):
                    raise ValueError("PDF worker could not enter the resource boundary")
                if not kernel.SetEvent(gate):
                    raise ValueError("PDF worker start gate failed")
                data, _ = child.communicate(timeout=12)
                if child.returncode or len(data) > 5 * 1024 * 1024:
                    raise ValueError("PDF worker rejected the file")
                return data
            except BaseException:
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
