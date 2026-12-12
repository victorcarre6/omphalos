from __future__ import annotations

import json
import subprocess
import time
from typing import Any


FASTFETCH_STRUCTURE = (
    "Title:OS:Host:Kernel:Uptime:CPU:CPUUsage:Loadavg:GPU:Memory:Swap:Disk:Battery"
)
MAX_RESPONSE_BYTES = 1024 * 1024
MIB = 1024 * 1024


def _module(payload: list[dict[str, Any]], name: str, default: Any) -> Any:
    for item in payload:
        if item.get("type") == name and "error" not in item:
            return item.get("result", default)

    return default


def _memory(payload: Any) -> tuple[int, int]:
    if isinstance(payload, dict):
        return int(payload.get("total") or 0), int(payload.get("used") or 0)
    if isinstance(payload, list):
        total = sum(int(item.get("total") or 0) for item in payload)
        used = sum(int(item.get("used") or 0) for item in payload)

        return total, used

    return 0, 0


def _gpus(payload: Any) -> list[dict[str, Any]]:
    gpus = []
    for index, gpu in enumerate(payload if isinstance(payload, list) else []):
        memory = gpu.get("memory") or {}
        dedicated = memory.get("dedicated") or {}
        shared = memory.get("shared") or {}
        selected = dedicated if dedicated.get("total") else shared
        gpus.append(
            {
                "id": str(gpu.get("index") if gpu.get("index") is not None else index),
                "name": str(gpu.get("name") or "GPU"),
                "vendor": str(gpu.get("vendor") or ""),
                "driver_version": str(gpu.get("driver") or ""),
                "utilization_percent": gpu.get("coreUsage"),
                "temperature_c": gpu.get("temperature"),
                "memory_total_bytes": int(selected.get("total") or 0),
                "memory_used_bytes": int(selected.get("used") or 0),
                "power_watts": None,
            }
        )

    return gpus


def _enrich_nvidia_gpus(metrics: dict[str, Any], output: bytes) -> None:
    """Complète les compteurs NVIDIA absents de fastfetch."""

    # lignes nvidia-smi dans l'ordre des GPU NVIDIA fastfetch
    rows = []
    for line in output.decode().splitlines():
        fields = [field.strip() for field in line.split(",")]
        if len(fields) != 4:
            continue
        try:
            rows.append([float(value) for value in fields])
        except ValueError:
            continue

    nvidia_gpus = [
        gpu for gpu in metrics["gpus"] if gpu["vendor"].lower() == "nvidia"
    ]
    for gpu, row in zip(nvidia_gpus, rows):
        _, utilization, memory_total, memory_used = row
        gpu["utilization_percent"] = utilization
        gpu["memory_total_bytes"] = round(memory_total * MIB)
        gpu["memory_used_bytes"] = round(memory_used * MIB)


def _filesystems(payload: Any) -> list[dict[str, Any]]:
    filesystems = []
    for disk in payload if isinstance(payload, list) else []:
        if "Regular" not in (disk.get("volumeType") or []):
            continue
        size = disk.get("bytes") or {}
        total = int(size.get("total") or 0)
        used = int(size.get("used") or 0)
        filesystems.append(
            {
                "mountpoint": str(disk.get("mountpoint") or ""),
                "device": disk.get("mountFrom"),
                "filesystem": str(disk.get("filesystem") or ""),
                "total_bytes": total,
                "used_bytes": used,
                "available_bytes": int(size.get("available") or 0),
                "usage_percent": round(used / total * 100, 1) if total else None,
            }
        )

    return filesystems


def normalize_fastfetch(payload: list[dict[str, Any]]) -> dict[str, Any]:
    """Normalise la sortie JSON fastfetch vers le contrat métrique Omphalos."""

    # modules principaux
    title = _module(payload, "Title", {})
    os_info = _module(payload, "OS", {})
    host = _module(payload, "Host", {}) or {}
    kernel = _module(payload, "Kernel", {})
    uptime = _module(payload, "Uptime", {})
    cpu = _module(payload, "CPU", {})
    cpu_usage = _module(payload, "CPUUsage", [])
    load = _module(payload, "Loadavg", [])
    memory_total, memory_used = _memory(_module(payload, "Memory", {}))
    swap_total, swap_used = _memory(_module(payload, "Swap", {}))

    # identité et charge
    model_parts = [host.get("vendor"), host.get("name"), host.get("version")]
    model = " · ".join(dict.fromkeys(str(value) for value in model_parts if value))
    cores = cpu.get("cores") or {}
    usage = [float(value) for value in cpu_usage if isinstance(value, (int, float))]
    load = [float(value) for value in load if isinstance(value, (int, float))]
    load = (load + [0.0, 0.0, 0.0])[:3]

    # alimentation
    batteries = _module(payload, "Battery", [])
    power = None
    if isinstance(batteries, list) and batteries:
        power = {
            "ac_connected": any("AC" in str(item.get("status")) for item in batteries),
            "batteries": [
                {
                    "id": str(index),
                    "model": str(item.get("modelName") or "Battery"),
                    "status": str(item.get("status") or "Unknown"),
                    "capacity_percent": item.get("capacity"),
                }
                for index, item in enumerate(batteries)
            ],
        }

    return {
        "schema_version": "1.0",
        "agent": {"name": "omphalos-ssh-fastfetch", "version": "1.0.0"},
        "collected_at": int(time.time()),
        "collection_duration_ms": 0,
        "system": {
            "hostname": str(title.get("hostName") or ""),
            "os": {"pretty_name": str(os_info.get("prettyName") or "")},
            "kernel": str(kernel.get("release") or ""),
            "architecture": str(kernel.get("architecture") or ""),
            "model": model,
            "uptime_seconds": round(float(uptime.get("uptime") or 0) / 1000),
        },
        "cpu": {
            "model": str(cpu.get("cpu") or ""),
            "logical_cores": int(cores.get("logical") or 0),
            "physical_cores": cores.get("physical"),
            "usage_percent": round(sum(usage) / len(usage), 1) if usage else None,
            "load_1m": round(load[0], 2),
            "load_5m": round(load[1], 2),
            "load_15m": round(load[2], 2),
            "temperature_c": cpu.get("temperature"),
        },
        "memory": {
            "total_bytes": memory_total,
            "used_bytes": memory_used,
            "available_bytes": max(0, memory_total - memory_used),
            "usage_percent": round(memory_used / memory_total * 100, 1) if memory_total else None,
        },
        "swap": {
            "total_bytes": swap_total,
            "used_bytes": swap_used,
            "available_bytes": max(0, swap_total - swap_used),
            "usage_percent": round(swap_used / swap_total * 100, 1) if swap_total else None,
        },
        "gpus": _gpus(_module(payload, "GPU", [])),
        "filesystems": _filesystems(_module(payload, "Disk", [])),
        "power": power,
        "capabilities": ["system", "cpu", "memory", "swap", "gpu", "filesystems", "power"],
        "errors": [],
    }


def collect_remote(host: str) -> dict[str, Any]:
    """Collecte les métriques fastfetch d'un alias SSH borné."""

    # collecte distante sans shell local
    command = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=4",
        host,
        "fastfetch",
        "--format", "json",
        "--structure", FASTFETCH_STRUCTURE,
    ]
    result = subprocess.run(command, capture_output=True, check=True, timeout=12)
    if len(result.stdout) > MAX_RESPONSE_BYTES:
        raise ValueError("fastfetch response exceeds 1 MiB")
    payload = json.loads(result.stdout)
    if not isinstance(payload, list):
        raise ValueError("invalid fastfetch response")

    metrics = normalize_fastfetch(payload)

    # fastfetch n'expose pas les compteurs des cartes NVIDIA
    has_nvidia = any(gpu["vendor"].lower() == "nvidia" for gpu in metrics["gpus"])
    if has_nvidia:
        nvidia_command = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", "ConnectTimeout=4",
            host,
            "nvidia-smi",
            "--query-gpu=index,utilization.gpu,memory.total,memory.used",
            "--format=csv,noheader,nounits",
        ]
        try:
            nvidia = subprocess.run(
                nvidia_command,
                capture_output=True,
                check=True,
                timeout=8,
            )
            _enrich_nvidia_gpus(metrics, nvidia.stdout)
        except (subprocess.SubprocessError, OSError):
            metrics["errors"].append("nvidia-smi metrics unavailable")

    return metrics
