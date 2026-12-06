import unittest
from unittest.mock import patch

from backend import docker_client


class DockerLogTests(unittest.TestCase):
    def test_decodes_multiplexed_logs(self) -> None:
        first = b"first line\n"
        second = b"second line\n"
        payload = (
            bytes([1, 0, 0, 0])
            + len(first).to_bytes(4, "big")
            + first
            + bytes([2, 0, 0, 0])
            + len(second).to_bytes(4, "big")
            + second
        )

        self.assertEqual(
            docker_client._decode_logs(payload),
            "first line\nsecond line",
        )

    def test_decodes_plain_tty_logs_and_removes_ansi(self) -> None:
        payload = b"\x1b[31merror\x1b[0m\n"

        self.assertEqual(docker_client._decode_logs(payload), "error")


class DockerContainerTests(unittest.TestCase):
    def test_normalizes_container_without_exposing_environment(self) -> None:
        summary = {
            "Id": "abcdef1234567890",
            "Names": ["/argos"],
            "Image": "argos:latest",
            "State": "running",
            "Status": "Up 2 hours (healthy)",
            "Ports": [{"PrivatePort": 8080, "PublicPort": 1207, "Type": "tcp"}],
            "Mounts": [
                {
                    "Type": "bind",
                    "Source": "/secret/host/path",
                    "Destination": "/data",
                    "RW": False,
                }
            ],
        }
        inspect = {
            "Config": {"Env": ["SECRET=never-return-this"]},
            "State": {
                "Status": "running",
                "Running": True,
                "StartedAt": "2026-08-11T10:00:00.123456789Z",
                "ExitCode": 0,
                "OOMKilled": False,
                "Health": {"Status": "healthy"},
            },
            "HostConfig": {
                "NanoCpus": 2_000_000_000,
                "Memory": 536_870_912,
                "RestartPolicy": {"Name": "unless-stopped"},
            },
            "NetworkSettings": {"Networks": {"argos_default": {}}},
            "RestartCount": 1,
        }

        with (
            patch.object(docker_client, "_get_json", return_value=inspect),
            patch.object(
                docker_client, "_container_logs", return_value=("ready", None)
            ),
        ):
            container = docker_client._container_details(summary)

        self.assertEqual(container["name"], "argos")
        self.assertEqual(container["ports"], ["1207:8080/tcp"])
        self.assertEqual(container["cpu_limit"], 2)
        self.assertEqual(container["mounts"][0]["destination"], "/data")
        self.assertNotIn("source", container["mounts"][0])
        self.assertNotIn("command", container)
        self.assertNotIn("Config", container)

    def test_inspection_failure_is_isolated_to_one_container(self) -> None:
        summary = {
            "Id": "abcdef1234567890",
            "Names": ["/removed"],
            "Image": "removed:latest",
            "State": "exited",
            "Status": "Exited",
        }

        with patch.object(
            docker_client,
            "_container_details",
            side_effect=docker_client.DockerUnavailableError("not found"),
        ):
            container = docker_client._container_details_safe(summary)

        self.assertEqual(container["name"], "removed")
        self.assertEqual(container["log_error"], "not found")


if __name__ == "__main__":
    unittest.main()
