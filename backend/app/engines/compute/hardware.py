"""Hardware detection for the compute layer.

Every probe is defensive: a missing driver, tool or permission never raises.
The corresponding field is reported as unavailable with an explanation instead.
"""

import ctypes
import logging
import os
import platform
import re
import shutil
import struct
import subprocess

from app.engines.compute.schemas import CpuInfo, GpuInfo

logger = logging.getLogger("dataworkbench.compute")

_NVIDIA_SMI_QUERY = [
    "--query-gpu=name,memory.total,memory.free,driver_version",
    "--format=csv,noheader,nounits",
]
_CUDA_VERSION_RE = re.compile(r"CUDA (?:UMD )?Version:\s*([\d.]+)")
_MIB = 1024 * 1024


def _no_window_flags() -> int:
    """Hide console windows for subprocesses spawned from the API server."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run_nvidia_smi(argument: list[str], timeout: float = 5.0) -> str | None:
    executable = shutil.which("nvidia-smi")
    if executable is None:
        return None
    try:
        completed = subprocess.run(
            [executable, *argument],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_no_window_flags(),
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("nvidia-smi probe failed: %s", exc)
        return None
    if completed.returncode != 0:
        logger.info("nvidia-smi exited with %s", completed.returncode)
        return None
    return completed.stdout


def _windows_cpu_name() -> str | None:
    if os.name != "nt":
        return None
    try:
        import winreg  # type: ignore[import-not-found]

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "ProcessorNameString")
            return str(value).strip() or None
    except (OSError, ImportError):
        return None


def _windows_physical_cores() -> int | None:
    """Count processor-core records via GetLogicalProcessorInformationEx."""
    try:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        length = ctypes.c_ulong(0)
        kernel32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(length))
        if length.value == 0:
            return None
        buffer = ctypes.create_string_buffer(length.value)
        if not kernel32.GetLogicalProcessorInformationEx(
            0, buffer, ctypes.byref(length)
        ):
            return None
        data = bytes(buffer)
        cores = 0
        offset = 0
        while offset < length.value:
            relationship, size = struct.unpack_from("II", data, offset)
            if relationship == 0:  # RelationProcessorCore
                cores += 1
            if size <= 0:
                break
            offset += size
        return cores or None
    except (AttributeError, OSError, struct.error):
        return None


def _physical_cores(logical: int | None) -> int | None:
    if os.name == "nt":
        return _windows_physical_cores()
    return None if logical is None else max(1, logical)


def _total_memory_bytes() -> int | None:
    try:
        if os.name == "nt":
            class _MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemoryStatus()
            status.dwLength = ctypes.sizeof(_MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
                return int(status.ullTotalPhys)
            return None
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, AttributeError):
        return None
    return None


def detect_cpu() -> CpuInfo:
    """CPU name, core counts, architecture and total RAM (best effort)."""
    uname = platform.uname()
    name = _windows_cpu_name() or uname.processor or platform.machine() or "Unknown CPU"
    logical = os.cpu_count()
    physical = _physical_cores(logical)
    return CpuInfo(
        name=name,
        physical_cores=physical,
        logical_cores=logical,
        architecture=uname.machine or "unknown",
        platform=f"{uname.system} {uname.release}".strip(),
        total_memory_bytes=_total_memory_bytes(),
    )


def detect_gpu() -> GpuInfo:
    """NVIDIA GPU via nvidia-smi; an absent driver/tool yields available=False."""
    output = _run_nvidia_smi(_NVIDIA_SMI_QUERY)
    if output is None:
        return GpuInfo(
            available=False,
            detail="nvidia-smi was not found or could not query an NVIDIA GPU.",
        )
    first_line = output.strip().splitlines()[0] if output.strip() else ""
    parts = [part.strip() for part in first_line.split(",")]
    if len(parts) < 4:
        return GpuInfo(available=False, detail="nvidia-smi returned an unexpected format.")

    name, memory_total, memory_free, driver = parts[:4]
    try:
        total_bytes = int(float(memory_total)) * _MIB
        free_bytes = int(float(memory_free)) * _MIB
    except ValueError:
        total_bytes = free_bytes = None

    cuda_version: str | None = None
    header = _run_nvidia_smi([], timeout=5.0)
    if header:
        match = _CUDA_VERSION_RE.search(header)
        if match:
            cuda_version = match.group(1)

    return GpuInfo(
        available=True,
        name=name or None,
        memory_total_bytes=total_bytes,
        memory_free_bytes=free_bytes,
        driver_version=driver or None,
        cuda_driver_version=cuda_version,
        detail="NVIDIA GPU detected through nvidia-smi.",
    )
