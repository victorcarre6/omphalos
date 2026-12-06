import json
import os
import tempfile
import urllib.error
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import server
from backend.server import Machine, load_machines, load_services
from tests.toml_inline import dumps


class ConfigTests(unittest.TestCase):
    def test_example_service_pointers(self) -> None:
        path = Path(__file__).parents[2] / "config" / "services.example.toml"
        services = {service.id: service for service in load_services(path)}

        self.assertEqual(services["wiki"].url, "http://wiki.example.lan:8080")
        self.assertEqual(services["wiki"].health_url, "http://wiki.example.lan:8080/health")
        self.assertEqual(services["wiki"].favicon_url, "/service-icons/book-open.svg")
        self.assertEqual(services["notebook"].health_url, "http://192.0.2.10:8888")  # repli sur url
        self.assertEqual(
            sorted(services),
            ["alexandria", "argos", "notebook", "trace-viewer", "unsloth-studio", "webcrawler", "wiki"],
        )

    def test_example_icons_are_published_files(self) -> None:
        root = Path(__file__).parents[2]
        services = load_services(root / "config" / "services.example.toml")

        for service in services:
            with self.subTest(service=service.id):
                icon = root / "public" / service.favicon_url.lstrip("/")
                self.assertTrue(icon.is_file())
                self.assertNotIn(".local.", icon.name)  # logos tiers : locaux, non publiés

    def test_local_catalogues_load_when_present(self) -> None:
        """Catalogues propres à l'hôte : non vides s'ils existent (absents d'un clone neuf)."""

        config = Path(__file__).parents[2] / "config"
        for name, load in (("services", load_services), ("machines", load_machines)):
            path = config / f"{name}.local.toml"
            if path.exists():
                with self.subTest(catalogue=name):
                    self.assertTrue(load(path))

    def test_loads_valid_services_and_ignores_bad_entries(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "services.toml"
            path.write_text(
                dumps(
                    {
                        "services": [
                            {
                                "id": "one",
                                "name": "One",
                                "url": "http://localhost:1",
                                "favicon_url": "/service-icons/one.svg",
                            },
                            {"id": "bad", "name": "Bad", "url": "javascript:alert(1)"},
                            {
                                "id": "one",
                                "name": "Duplicate",
                                "url": "http://localhost:2",
                            },
                        ]
                    }
                )
            )
            services = load_services(path)
        self.assertEqual([service.id for service in services], ["one"])
        self.assertEqual(services[0].health_url, "http://localhost:1")
        self.assertEqual(services[0].favicon_url, "/service-icons/one.svg")

    def test_malformed_config_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "services.toml"
            path.write_text("services = [ {", encoding="utf-8")
            self.assertEqual(load_services(path), [])

    def test_example_catalogues_are_valid(self) -> None:
        config = Path(__file__).parents[2] / "config"
        self.assertTrue(load_services(config / "services.example.toml"))
        self.assertTrue(load_machines(config / "machines.example.toml"))

    def test_loads_local_relay_and_mount_machines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "machines.toml"
            path.write_text(
                dumps(
                    {
                        "machines": [
                            {
                                "id": "server",
                                "name": "Server",
                                "address": "192.0.2.10",
                                "source": "local",
                            },
                            {
                                "id": "workstation",
                                "name": "Workstation",
                                "address": "192.0.2.20",
                                "source": "relay",
                                "metrics_url": "http://host:8766/metrics/workstation",
                            },
                            {
                                "id": "nas",
                                "name": "NAS",
                                "address": "server:/srv/nas",
                                "source": "mount",
                                "mount_path": "/srv/nas",
                            },
                            {"id": "bad", "name": "Bad", "address": "192.0.2.254"},
                        ]
                    }
                )
            )
            machines = load_machines(path)
        self.assertEqual([machine.id for machine in machines], ["server", "workstation", "nas"])
        self.assertEqual(machines[0].source, "local")
        self.assertEqual(machines[1].metrics_url, "http://host:8766/metrics/workstation")
        self.assertEqual(machines[2].mount_path, "/srv/nas")


class InfraDefaultsTests(unittest.TestCase):
    def test_hostname_defaults_to_system_name(self) -> None:
        environment = {key: value for key, value in os.environ.items() if key != "OMPHALOS_HOSTNAME"}
        with (
            patch.dict(os.environ, environment, clear=True),
            patch.object(server.socket, "gethostname", return_value="box"),
        ):
            self.assertEqual(server.host_metrics()["hostname"], "box")

    def test_machine_status_exposes_source(self) -> None:
        mount = Machine(id="store", name="Store", address="192.0.2.5", source="mount", mount_path="/srv/store")
        relay = Machine(id="ws", name="WS", address="192.0.2.6", source="relay", metrics_url="http://relay.example.lan/m")

        with (
            patch.object(server, "_read", return_value=""),
            patch.object(server.urllib.request, "urlopen", side_effect=urllib.error.URLError("down")),
        ):
            statuses = [server.collect_machine(machine, {}) for machine in (mount, relay)]

        self.assertEqual([status["source"] for status in statuses], ["mount", "relay"])
        self.assertEqual(statuses[0]["error"], "/srv/store is not mounted on the host")


class MetricsTests(unittest.TestCase):
    def test_local_power_uses_agent_contract(self) -> None:
        host = {
            "hostname": "server",
            "os": "Debian",
            "kernel": "6.12",
            "model": "ThinkPad L390",
            "cpu_model": "Intel",
            "cpu_count": 4,
            "cpu_temperature": 55.0,
            "load_1m": 0.1,
            "load_5m": 0.2,
            "load_15m": 0.3,
            "memory_total": 8_000,
            "memory_used": 4_000,
            "swap_total": 2_000,
            "swap_used": 500,
            "filesystems": [],
            "uptime_seconds": 100,
            "power": {
                "model": "01AV482",
                "capacity": 80,
                "status": "Charging",
                "ac_connected": True,
            },
        }

        metrics = server._local_agent_metrics(host)

        self.assertTrue(metrics["power"]["ac_connected"])
        self.assertEqual(metrics["power"]["batteries"][0]["capacity_percent"], 80)

    def test_cpu_temperature_ignores_non_cpu_hwmon(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            proc = root / "proc"
            host = root / "host"
            proc.mkdir()
            (proc / "cpuinfo").write_text("model name : Test CPU\n")
            cpu = host / "sys/class/hwmon/hwmon0"
            disk = host / "sys/class/hwmon/hwmon1"
            cpu.mkdir(parents=True)
            disk.mkdir(parents=True)
            (cpu / "name").write_text("coretemp")
            (cpu / "temp1_input").write_text("55000")
            (disk / "name").write_text("nvme")
            (disk / "temp1_input").write_text("90000")

            with (
                patch.object(server, "PROC_PATH", proc),
                patch.object(server, "HOST_PATH", host),
            ):
                model, temperature = server._cpu_info()

        self.assertEqual(model, "Test CPU")
        self.assertEqual(temperature, 55.0)

    def test_mount_metrics_use_configured_address(self) -> None:
        machine = Machine(
            id="nas",
            name="NAS",
            address="server:/srv/nas",
            source="mount",
            mount_path="/srv/nas",
        )
        mounts = "/dev/sdb1 /srv/nas ext4 rw 0 0"
        usage = SimpleNamespace(total=1000, used=250, free=750)

        with (
            patch.object(server, "_read", return_value=mounts),
            patch.object(server.shutil, "disk_usage", return_value=usage),
        ):
            metrics = server._mounted_storage_metrics(machine)

        filesystem = metrics["filesystems"][0]
        self.assertEqual(filesystem["mountpoint"], "/srv/nas")
        self.assertEqual(filesystem["usage_percent"], 25.0)

    def test_relay_uses_bearer_token(self) -> None:
        machine = Machine(
            id="workstation",
            name="Workstation",
            address="192.0.2.20",
            source="relay",
            metrics_url="http://host:8766/metrics/workstation",
        )
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"schema_version":"1.0"}'

        with (
            patch.object(server, "MACHINE_CONTROL_TOKEN", "secret"),
            patch.object(server.urllib.request, "urlopen", return_value=response) as open_url,
        ):
            result = server.collect_machine(machine, {})

        request = open_url.call_args.args[0]
        self.assertEqual(result["status"], "online")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")


class KioskControlTests(unittest.TestCase):
    def test_kiosk_control_uses_host_api_with_token(self) -> None:
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"view":"health"}'

        with (
            patch.object(server, "KIOSK_CONTROL_URL", "http://host:8765"),
            patch.object(server, "KIOSK_CONTROL_TOKEN", "secret"),
            patch.object(server.urllib.request, "urlopen", return_value=response) as open_url,
        ):
            result = server.kiosk_control("POST", "health")

        request = open_url.call_args.args[0]
        self.assertEqual(result, {"view": "health"})
        self.assertEqual(request.full_url, "http://host:8765/view")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")
        self.assertEqual(json.loads(request.data), {"view": "health"})

    def test_kiosk_control_rejects_unknown_response(self) -> None:
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"view":"metrics"}'

        with (
            patch.object(server, "KIOSK_CONTROL_URL", "http://host:8765"),
            patch.object(server, "KIOSK_CONTROL_TOKEN", "secret"),
            patch.object(server.urllib.request, "urlopen", return_value=response),
        ):
            with self.assertRaisesRegex(ValueError, "invalid kiosk response"):
                server.kiosk_control("GET")


if __name__ == "__main__":
    unittest.main()
