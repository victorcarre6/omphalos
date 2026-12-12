import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.remote_metrics import _enrich_nvidia_gpus, collect_remote, normalize_fastfetch


class RemoteMetricsTests(unittest.TestCase):
    def test_normalizes_fastfetch_modules(self) -> None:
        payload = [
            {"type": "Title", "result": {"hostName": "workstation"}},
            {"type": "OS", "result": {"prettyName": "Arch Linux"}},
            {"type": "Kernel", "result": {"release": "7.1", "architecture": "x86_64"}},
            {"type": "Uptime", "result": {"uptime": 12_000}},
            {"type": "CPU", "result": {"cpu": "Ryzen", "cores": {"physical": 8, "logical": 16}}},
            {"type": "CPUUsage", "result": [10.0, 30.0]},
            {"type": "Loadavg", "result": [1.0, 2.0, 3.0]},
            {"type": "Memory", "result": {"total": 1000, "used": 250}},
            {"type": "Swap", "result": [{"total": 500, "used": 100}]},
            {"type": "GPU", "result": []},
            {"type": "Disk", "result": []},
            {"type": "Battery", "result": []},
        ]

        metrics = normalize_fastfetch(payload)

        self.assertEqual(metrics["system"]["hostname"], "workstation")
        self.assertEqual(metrics["system"]["uptime_seconds"], 12)
        self.assertEqual(metrics["cpu"]["usage_percent"], 20.0)
        self.assertEqual(metrics["memory"]["usage_percent"], 25.0)
        self.assertEqual(metrics["swap"]["total_bytes"], 500)

    def test_collect_remote_uses_bounded_ssh_command(self) -> None:
        completed = unittest.mock.MagicMock()
        completed.stdout = b"[]"

        with patch("backend.remote_metrics.subprocess.run", return_value=completed) as run:
            collect_remote("workstation")

        command = run.call_args.args[0]
        self.assertEqual(command[:5], ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4"])
        self.assertEqual(command[5], "workstation")
        self.assertEqual(run.call_args.kwargs["timeout"], 12)
        self.assertEqual(run.call_count, 1)

    def test_collect_remote_reads_nvidia_smi_when_fastfetch_sees_nvidia(self) -> None:
        fastfetch = unittest.mock.MagicMock()
        fastfetch.stdout = b'[{"type": "GPU", "result": [{"vendor": "NVIDIA", "name": "RTX"}]}]'
        nvidia = unittest.mock.MagicMock()
        nvidia.stdout = b"0, 11, 16303, 909\n"

        with patch("backend.remote_metrics.subprocess.run", side_effect=[fastfetch, nvidia]) as run:
            metrics = collect_remote("workstation")

        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][6], "nvidia-smi")
        self.assertEqual(metrics["gpus"][0]["utilization_percent"], 11)

    def test_enriches_nvidia_usage_and_memory(self) -> None:
        metrics = {
            "gpus": [
                {"vendor": "NVIDIA"},
                {"vendor": "AMD"},
                {"vendor": "NVIDIA"},
            ]
        }
        output = b"0, 11, 16303, 909\n1, 0, 16303, 19\n"

        _enrich_nvidia_gpus(metrics, output)

        first, _, second = metrics["gpus"]
        self.assertEqual(first["utilization_percent"], 11)
        self.assertEqual(first["memory_total_bytes"], 16303 * 1024 * 1024)
        self.assertEqual(second["memory_used_bytes"], 19 * 1024 * 1024)


class RelayTargetsTests(unittest.TestCase):
    def test_targets_come_from_environment(self) -> None:
        path = Path(__file__).parents[2] / "machine-control.py"
        spec = importlib.util.spec_from_file_location("machine_control", path)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"OMPHALOS_MACHINE_TARGETS": "alpha, beta,"}):
            spec.loader.exec_module(module)

        self.assertEqual(module.TARGETS, {"alpha": "alpha", "beta": "beta"})
