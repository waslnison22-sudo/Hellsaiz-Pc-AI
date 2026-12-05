"""Extended, honest system metrics: CPU, RAM, GPU, VRAM, disk and temperature.

GPU values come from NVML or ``nvidia-smi``; when neither reports (for example
an AMD card without a supported counter) the value is ``None`` and the UI shows
«Недоступно» instead of inventing a number.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass

try:  # pragma: no cover - hardware dependent
    import pynvml  # type: ignore[import-untyped]

    try:
        pynvml.nvmlInit()
        _GPU_HANDLE = pynvml.nvmlDeviceGetHandleByIndex(0)
        GPU_AVAILABLE = True
    except Exception:  # noqa: BLE001 - NVML init may fail on any machine
        _GPU_HANDLE = None
        GPU_AVAILABLE = False
except ImportError:
    pynvml = None  # type: ignore[assignment]
    _GPU_HANDLE = None
    GPU_AVAILABLE = False


@dataclass(frozen=True)
class SystemMetrics:
    cpu: float | None
    ram: float | None
    gpu: float | None
    vram_percent: float | None
    disk_percent: float | None
    temperature: float | None
    gpu_name: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "cpu": self.cpu,
            "ram": self.ram,
            "gpu": self.gpu,
            "vram_percent": self.vram_percent,
            "disk_percent": self.disk_percent,
            "temperature": self.temperature,
            "gpu_name": self.gpu_name,
        }


def _safe(reader, default=None):
    try:
        return reader()
    except Exception:  # noqa: BLE001 - metrics must never raise
        logging.debug("metric read failed", exc_info=True)
        return default


_CPU_WARMED = False


def _read_cpu() -> float:
    global _CPU_WARMED
    import psutil

    # psutil returns 0.0 on the very first call without an interval: warm it once.
    if not _CPU_WARMED:
        psutil.cpu_percent(interval=None)
        _CPU_WARMED = True
    return float(psutil.cpu_percent(interval=None))


def _read_ram() -> float:
    import psutil

    return float(psutil.virtual_memory().percent)


def _read_disk() -> float | None:
    import psutil

    root = os.environ.get("SystemDrive", "C:") + "\\"
    return float(psutil.disk_usage(root).percent)


def _nvidia_smi(query: str) -> list[str] | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        result = subprocess.run(
            [exe, f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _read_gpu() -> tuple[float | None, float | None, float | None, str]:
    """Return (gpu_percent, vram_percent, temperature, name)."""
    if GPU_AVAILABLE and pynvml is not None:
        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(_GPU_HANDLE)
            memory = pynvml.nvmlDeviceGetMemoryInfo(_GPU_HANDLE)
            name = pynvml.nvmlDeviceGetName(_GPU_HANDLE)
            if isinstance(name, bytes):
                name = name.decode("utf-8", "ignore")
            vram = (float(memory.used) / float(memory.total) * 100.0) if memory.total else None
            return float(util.gpu), vram, None, str(name)
        except Exception:  # noqa: BLE001
            logging.debug("NVML query failed", exc_info=True)

    rows = _nvidia_smi("utilization.gpu,memory.used,memory.total,temperature.gpu,name")
    if rows:
        parts = [part.strip() for part in rows[0].split(",")]
        if len(parts) >= 5:
            def as_float(value: str) -> float | None:
                try:
                    return float(value)
                except ValueError:
                    return None

            used = as_float(parts[1])
            total = as_float(parts[2])
            vram = (used / total * 100.0) if used is not None and total else None
            return as_float(parts[0]), vram, as_float(parts[3]), parts[4]
    return None, None, None, ""


def _read_temperature() -> float | None:
    try:
        import psutil

        sensors = psutil.sensors_temperatures()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - Windows usually has no sensors here
        sensors = None
    if sensors:
        for entries in sensors.values():
            for entry in entries:
                if entry.current is not None:
                    return float(entry.current)
    rows = _nvidia_smi("temperature.gpu")
    if rows:
        try:
            return float(rows[0])
        except ValueError:
            return None
    return None


def extended_snapshot() -> SystemMetrics:
    gpu, vram, gpu_temp, name = _read_gpu()
    temperature = _safe(_read_temperature)
    if temperature is None:
        temperature = gpu_temp
    return SystemMetrics(
        cpu=_safe(_read_cpu),
        ram=_safe(_read_ram),
        gpu=gpu,
        vram_percent=vram,
        disk_percent=_safe(_read_disk),
        temperature=temperature,
        gpu_name=name,
    )


def system_snapshot() -> tuple[float, float, float | None]:
    """Backward-compatible (cpu, ram, gpu) snapshot."""
    metrics = extended_snapshot()
    return float(metrics.cpu or 0.0), float(metrics.ram or 0.0), metrics.gpu
