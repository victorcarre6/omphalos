import concurrent.futures
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from backend import argos, docker_client, server
from backend.snapshots import SnapshotSource, SnapshotStore


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "snapshots.sqlite3"
        self.store = SnapshotStore(self.path)
        self.sources = {}

    def route(self, path, method="GET"):
        handler = server.Handler.__new__(server.Handler)
        handler.server = SimpleNamespace(snapshots=self.sources)
        handler.path = path
        handler._json = Mock()
        getattr(handler, f"do_{method}")()
        response = handler._json.call_args
        return response.kwargs.get("status", 200), response.args[0]

    def start(self, source):
        self.addCleanup(source.stop)
        source.start()

    def until(self, predicate):
        deadline = time.monotonic() + 4
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("Expected background update did not arrive")
            time.sleep(0.005)

    def status_source(self, collect, budget=2):
        source = SnapshotSource(self.store, "status", collect, 60, budget)
        self.sources["status"] = source
        return source

    def test_empty_status_is_503_and_reads_do_not_start_collection(self):
        release = threading.Event()
        entered = threading.Event()

        def collect():
            entered.set()
            release.wait(3)
            return {"services": [], "checks": [], "host": {}, "machines": []}

        collector = Mock(side_effect=collect)
        source = self.status_source(collector)
        unavailable = (503, {"error": "Status unavailable"})
        self.assertEqual(self.route("/api/status?refresh=1"), unavailable)
        collector.assert_not_called()

        self.start(source)
        try:
            self.assertTrue(entered.wait(1))
            self.assertEqual(self.route("/api/status"), unavailable)
            self.assertEqual(
                self.route("/api/status/refresh", "POST"), (202, {"generated_at": None})
            )
            self.assertEqual(collector.call_count, 1)
        finally:
            release.set()
        self.until(lambda: source.read()["generated_at"] is not None)
        self.assertEqual(self.route("/api/status")[1]["machines"], [])

    def test_slow_system_collection_coalesces_concurrent_refreshes(self):
        release = threading.Event()
        entered = threading.Event()
        machine = server.Machine("one", "One", "host", "local")

        def slow_machine(*_args):
            entered.set()
            release.wait(3)
            return {"id": "one", "status": "offline"}

        with (
            patch.object(server, "_catalog", return_value=[]),
            patch.object(server, "_parse_machines", return_value=[machine]),
            patch.object(server, "host_metrics", return_value={}),
            patch.object(
                server, "collect_machine", return_value={"id": "one", "status": "online"}
            ) as collect,
            concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool,
        ):
            source = self.status_source(server.collect_status)
            self.start(source)
            self.until(lambda: source.read()["generated_at"] is not None)
            initial = self.route("/api/status")[1]
            generation = initial["generated_at"]
            collect.side_effect = slow_machine
            try:
                self.assertEqual(
                    self.route("/api/status/refresh", "POST"), (202, {"generated_at": generation})
                )
                self.assertTrue(entered.wait(1))
                requests = [
                    pool.submit(self.route, "/api/status/refresh", "POST") for _ in range(24)
                ]
                reads = [pool.submit(self.route, "/api/status?refresh=1") for _ in range(24)]
                for request in requests:
                    self.assertEqual(request.result(timeout=0.5), (202, {"generated_at": generation}))
                for read in reads:
                    self.assertEqual(read.result(timeout=0.5), (200, initial))
                self.assertEqual(collect.call_count, 2)
            finally:
                release.set()
            self.until(lambda: source.read()["generated_at"] > generation)
            self.assertEqual(self.route("/api/status")[1]["machines"][0]["status"], "offline")
            self.assertEqual(collect.call_count, 2)

    def test_elapsed_budget_keeps_last_data_and_does_not_start_a_second_worker(self):
        initial = {"services": [], "checks": [], "host": {}, "machines": []}
        release = threading.Event()

        def slow():
            release.wait(3)
            return {"machines": [{"status": "late result"}]}

        collect = Mock(return_value=initial)
        source = self.status_source(collect, budget=0.15)
        self.start(source)
        self.until(lambda: source.read()["generated_at"] is not None)
        generation = source.read()["generated_at"]
        collect.side_effect = slow
        try:
            source.request()
            self.until(lambda: source.read()["freshness"] == "stale")
            for _ in range(10):
                source.request()
            persisted = self.store.load("status")
            self.assertEqual(persisted.data, initial)
            self.assertEqual(persisted.generated_at, generation)
            self.assertGreater(persisted.checked_at, generation)
            self.assertIn("exceeded", persisted.error)
            self.assertEqual(collect.call_count, 2)
        finally:
            release.set()
        self.until(lambda: not source._active)
        self.assertEqual(source.read()["data"], initial)

    def test_restart_restores_success_and_latest_failed_attempt_then_updates_one_row(self):
        sample = {"services": [], "checks": [], "host": {}, "machines": []}
        collect = Mock(return_value=sample)
        source = self.status_source(collect)
        self.start(source)
        self.until(lambda: source.read()["generated_at"] is not None)
        collect.side_effect = ValueError("Invalid machines catalog")
        source.request()
        self.until(lambda: source.read()["error"] is not None)
        before = self.route("/api/status")
        self.assertEqual(before[1]["freshness"], "stale")
        source.stop()

        self.store = SnapshotStore(self.path)
        restarted = self.status_source(collect)
        self.assertEqual(self.route("/api/status"), before)
        collect.side_effect = None
        self.start(restarted)
        self.until(lambda: restarted.read()["freshness"] == "fresh")
        for _ in range(4):
            previous = restarted.request()
            self.until(lambda: restarted.read()["generated_at"] > previous)
        self.assertGreater(restarted.read()["generated_at"], before[1]["generated_at"])
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT source FROM snapshots").fetchall(), [("status",)])

    def test_argos_sources_are_independent_and_keep_the_fourth_run(self):
        progress = {"running": True, "progress": {"percent": 0.5, "completed": 0}}
        runs = [
            {"id": n, "status": "failed", "finished_at": "2026-11-28T12:00:00+00:00"}
            for n in range(4, 1, -1)
        ]
        runs.append({
            "id": 1,
            "status": "completed",
            "started_at": "2026-11-28T11:00:00+00:00",
            "finished_at": "2026-11-28T11:01:00+00:00",
            "result": {"new": 0, "failed_sources": 0},
            "result_json": "duplicate",
        })
        bad_history = threading.Event()
        url = "http://argos.test"
        paths = {
            "/api/refresh": progress,
            "/api/collection/runs?limit=50": {"runs": runs},
            "/api/cyber/refresh": {"running": False},
            "/api/cyber/collection/runs?limit=50": {"runs": []},
        }

        def upstream(request, timeout):
            self.assertEqual(timeout, argos.ARGOS_TIMEOUT)
            path = request.full_url.removeprefix(url)
            if path == "/api/collection/runs?limit=50" and bad_history.is_set():
                raise TimeoutError("history timed out")
            response = MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps(paths[path]).encode()
            return response

        service = SimpleNamespace(id="argos", url=url)
        with (
            patch.object(server, "load_services", return_value=[service]),
            patch.object(argos.urllib.request, "urlopen", side_effect=upstream) as fetch,
        ):
            self.sources = server.snapshot_sources(self.store)
            argos_sources = [source for name, source in self.sources.items() if name.startswith("argos.")]
            cold = self.route("/api/argos/status")[1]
            self.assertIn("cyber", cold)
            self.assertIsNone(cold["cyber"]["history"]["data"])
            self.assertEqual(cold["ia"]["progress"]["freshness"], "unavailable")
            fetch.assert_not_called()

            for source in argos_sources:
                self.start(source)
            self.until(lambda: all(source.read()["freshness"] == "fresh" for source in argos_sources))
            first = self.route("/api/argos/status")[1]
            self.assertEqual(first["cyber"]["history"]["data"], {"runs": []})
            latest = first["ia"]["history"]["data"]["runs"]
            self.assertEqual(latest[3]["result"]["new"], 0)
            self.assertNotIn("result_json", latest[3])
            self.assertEqual(first["ia"]["progress"]["data"]["progress"]["percent"], 0.5)
            self.assertEqual(first["ia"]["progress"]["data"]["progress"]["completed"], 0)
            self.assertIsNone(first["ia"]["progress"]["data"]["progress"]["failed"])

            bad_history.set()
            progress["progress"]["completed"] = 1
            before = self.sources["argos.ia.progress"].request()
            self.sources["argos.ia.history"].request()
            self.until(lambda: self.sources["argos.ia.history"].read()["freshness"] == "stale")
            self.until(lambda: self.sources["argos.ia.progress"].read()["generated_at"] > before)
            updated = self.route("/api/argos/status")[1]
            self.assertEqual(fetch.call_count, 6)
            self.assertEqual(updated["ia"]["progress"]["freshness"], "fresh")
            self.assertEqual(updated["ia"]["progress"]["data"]["progress"]["completed"], 1)
            self.assertEqual(updated["ia"]["history"]["data"]["runs"], latest)
            self.assertEqual(
                updated["ia"]["history"]["generated_at"], first["ia"]["history"]["generated_at"]
            )
            self.assertEqual(updated["ia"]["history"]["error"], "history timed out")
            self.assertEqual(updated["cyber"], first["cyber"])

            restarted = server.snapshot_sources(SnapshotStore(self.path))
            self.assertEqual(restarted["argos.ia.history"].read(), updated["ia"]["history"])

    def test_docker_summary_reads_shared_inventory_even_when_logs_are_blocked(self):
        calls = []
        logs_entered = threading.Event()
        release = threading.Event()
        summary = {"Id": "abcdef1234567890", "Names": ["/web"], "State": "running"}

        def docker(path, **_kwargs):
            calls.append(path)
            if path == "/containers/json?all=true":
                return json.dumps([summary]).encode()
            if path == "/containers/abcdef1234567890/json":
                return b'{"State":{"Running":true,"Status":"running"}}'
            if "/logs?" in path:
                logs_entered.set()
                release.wait(3)
                return b"ready"
            raise AssertionError(path)

        source = SnapshotSource(self.store, "docker", docker_client.collect_inventory, 60, 2)
        self.sources["docker"] = source
        url = "/api/containers?view=summary"
        with (
            patch.object(docker_client, "_get", side_effect=docker),
            patch.object(server, "DOCKER_CACHE", docker_client.DockerStatusCache()),
            concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool,
        ):
            self.assertIsNone(self.route(url)[1]["containers"])
            self.assertEqual(calls, [])
            self.start(source)
            self.until(lambda: source.read()["freshness"] == "fresh")
            response = self.route(url)[1]
            self.assertEqual(response["containers"][0]["name"], "web")
            self.assertEqual(calls, ["/containers/json?all=true"])

            full = pool.submit(self.route, "/api/containers")
            try:
                self.assertTrue(logs_entered.wait(1))
                read = pool.submit(self.route, url)
                self.assertEqual(read.result(timeout=0.5), (200, response))
                self.assertEqual(calls.count("/containers/json?all=true"), 1)
                self.assertEqual(sum("/logs?" in path for path in calls), 1)
            finally:
                release.set()
            self.assertEqual(full.result(timeout=1)[1]["containers"][0]["logs"], "ready")
