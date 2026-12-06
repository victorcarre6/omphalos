import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend import mcps
from backend.mcps import load_mcps, probe
from tests.toml_inline import dumps


def write_catalogue(directory: str, entries: list[dict]) -> Path:
    path = Path(directory) / "mcps.toml"
    path.write_text(dumps({"mcps": entries}), encoding="utf-8")
    return path


def single(entries: list[dict]) -> mcps.Mcp:
    with tempfile.TemporaryDirectory() as directory:
        return load_mcps(write_catalogue(directory, entries))[0]


class CatalogueTests(unittest.TestCase):
    def test_example_catalogue_states_and_probes(self) -> None:
        path = Path(__file__).parents[2] / "config" / "mcps.example.toml"
        servers = {server.id: server for server in load_mcps(path)}

        self.assertEqual(
            sorted(servers),
            ["alexandria-mcp", "argos-mcp", "notes-mcp", "search-mcp", "webcrawler-mcp"],
        )
        self.assertEqual(servers["search-mcp"].health_url, "http://search.example.lan:8765/health")
        self.assertEqual(len(servers["search-mcp"].tools), 1)
        self.assertEqual(servers["search-mcp"].state, "deployed")
        # serveur catalogué mais jamais démarré : déclaré, pas déployé
        self.assertEqual(servers["notes-mcp"].state, "declared")
        # serveur stdio : catalogué sans sonde
        self.assertEqual(servers["alexandria-mcp"].transport, "stdio")

    def test_example_optional_dependency(self) -> None:
        path = Path(__file__).parents[2] / "config" / "mcps.example.toml"
        servers = {server.id: server for server in load_mcps(path)}
        optional = [
            dependency.key
            for dependency in servers["search-mcp"].health_keys
            if not dependency.critical
        ]
        self.assertEqual(optional, ["cache"])

    def test_local_catalogue_loads_when_present(self) -> None:
        path = Path(__file__).parents[2] / "config" / "mcps.local.toml"
        if path.exists():
            self.assertTrue(load_mcps(path))

    def test_drops_entries_without_probe_and_duplicate_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = write_catalogue(
                directory,
                [
                    {
                        "id": "one",
                        "name": "One",
                        "health_url": "http://localhost:1/healthz",
                    },
                    {"id": "blind", "name": "Blind"},
                    {
                        "id": "one",
                        "name": "Duplicate",
                        "health_url": "http://localhost:2/healthz",
                    },
                    {
                        "id": "bad",
                        "name": "Bad",
                        "health_url": "javascript:alert(1)",
                    },
                ],
            )
            servers = load_mcps(path)

        self.assertEqual([server.id for server in servers], ["one"])

    def test_malformed_config_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mcps.toml"
            path.write_text("mcps = [ {", encoding="utf-8")
            self.assertEqual(load_mcps(path), [])


class VerdictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = single(
            [
                {
                    "id": "webcrawler",
                    "name": "Webcrawler",
                    "health_url": "http://localhost:1/health",
                    "health_keys": [
                        {"key": "searxng", "critical": True},
                        {"key": "ollama", "critical": False},
                    ],
                }
            ]
        )

    def test_all_dependencies_up_is_healthy(self) -> None:
        verdict = mcps._verdict(self.server, {"searxng": True, "ollama": True}, 200)
        self.assertEqual(verdict, "healthy")

    def test_optional_dependency_down_is_degraded(self) -> None:
        verdict = mcps._verdict(self.server, {"searxng": True, "ollama": False}, 200)
        self.assertEqual(verdict, "degraded")

    def test_critical_dependency_down_is_offline_whatever_the_code(self) -> None:
        verdict = mcps._verdict(self.server, {"searxng": False, "ollama": True}, 200)
        self.assertEqual(verdict, "down")

    def test_expected_field_mismatch_is_offline(self) -> None:
        server = single(
            [
                {
                    "id": "chiron",
                    "name": "Chiron",
                    "health_url": "http://localhost:1/healthz",
                    "expect": {"status": "ok"},
                }
            ]
        )
        self.assertEqual(mcps._verdict(server, {"status": "ok"}, 200), "healthy")
        self.assertEqual(mcps._verdict(server, {"status": "degraded"}, 200), "down")

    def test_unparsable_body_falls_back_on_the_http_code(self) -> None:
        server = single(
            [{"id": "x", "name": "X", "health_url": "http://localhost:1/healthz"}]
        )
        self.assertEqual(mcps._verdict(server, None, 200), "healthy")
        self.assertEqual(mcps._verdict(server, None, 404), "degraded")
        self.assertEqual(mcps._verdict(server, None, 502), "down")


class ProbeTests(unittest.TestCase):
    def test_declared_server_refusing_the_connection_is_not_a_failure(self) -> None:
        server = single(
            [
                {
                    "id": "memory-mcp",
                    "name": "memory-mcp",
                    "state": "declared",
                    "health_url": "http://localhost:8767/healthz",
                }
            ]
        )
        with patch(
            "backend.mcps.urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ):
            check = probe(server)

        self.assertEqual(check["status"], "stopped")
        self.assertIsNone(check["status_code"])

    def test_deployed_server_refusing_the_connection_is_offline(self) -> None:
        server = single(
            [
                {
                    "id": "chiron",
                    "name": "Chiron",
                    "health_url": "http://localhost:8782/healthz",
                }
            ]
        )
        with patch(
            "backend.mcps.urllib.request.urlopen",
            side_effect=urllib.error.URLError("Connection refused"),
        ):
            check = probe(server)

        self.assertEqual(check["status"], "down")
        self.assertIn("Connection refused", check["error"])

    def test_body_of_a_503_still_feeds_the_dependency_chips(self) -> None:
        server = single(
            [
                {
                    "id": "webcrawler",
                    "name": "Webcrawler",
                    "health_url": "http://localhost:1/health",
                    "health_keys": [
                        {"key": "searxng", "label": "SearXNG", "critical": True},
                        {"key": "ollama", "label": "Ollama", "critical": False},
                    ],
                    "facts": [{"key": "model", "label": "Modèle"}],
                }
            ]
        )
        body = json.dumps(
            {"searxng": False, "ollama": False, "error": "connexion refusée"}
        ).encode()
        error = urllib.error.HTTPError(
            server.health_url, 503, "Service Unavailable", {}, io.BytesIO(body)
        )
        with patch("backend.mcps.urllib.request.urlopen", side_effect=error):
            check = probe(server)

        self.assertEqual(check["status"], "down")
        self.assertEqual(check["status_code"], 503)
        self.assertEqual(
            [(dependency["label"], dependency["ok"]) for dependency in check["dependencies"]],
            [("SearXNG", False), ("Ollama", False)],
        )

    def test_counters_are_read_from_the_probe_body(self) -> None:
        server = single(
            [
                {
                    "id": "chiron",
                    "name": "Chiron",
                    "health_url": "http://localhost:1/healthz",
                    "expect": {"status": "ok"},
                    "facts": [
                        {"key": "chunks", "label": "Chunks"},
                        {"key": "docs", "label": "Documents"},
                    ],
                }
            ]
        )
        body = json.dumps({"status": "ok", "chunks": 9991, "docs": 41}).encode()

        class Response(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        with patch(
            "backend.mcps.urllib.request.urlopen", return_value=Response(body)
        ):
            check = probe(server)

        self.assertEqual(check["status"], "healthy")
        self.assertEqual(
            [(fact["label"], fact["value"]) for fact in check["facts"]],
            [("Chunks", "9991"), ("Documents", "41")],
        )

    def test_a_stdio_server_is_never_probed(self) -> None:
        server = single(
            [{"id": "local", "name": "Local", "transport": "stdio", "url": ""}]
        )
        with patch("backend.mcps.urllib.request.urlopen") as urlopen:
            check = probe(server)

        urlopen.assert_not_called()
        self.assertEqual(check["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
