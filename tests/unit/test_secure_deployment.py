"""Regression checks for secure Docker defaults and legacy configuration."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from metronix.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]


class TestSecureDeployment(unittest.TestCase):
    def test_docker_image_requires_auth_independently_of_compose(self):
        dockerfile = (ROOT / "Dockerfile").read_text()
        self.assertIn("METRONIX_REQUIRE_AUTH=true", dockerfile)
        with (
            patch.dict(
                os.environ, {"AUTH_ENABLED": "false", "METRONIX_REQUIRE_AUTH": "true"}, clear=True
            ),
            self.assertRaisesRegex(RuntimeError, "AUTH_ENABLED=false"),
        ):
            Settings(_env_file=None).validate_auth_deployment()

    def test_authenticated_docker_and_explicit_local_development_can_start(self):
        for env in (
            {"AUTH_ENABLED": "true", "METRONIX_REQUIRE_AUTH": "true"},
            {"AUTH_ENABLED": "false"},
        ):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                Settings(_env_file=None).validate_auth_deployment()

    def test_default_compose_ports_are_loopback_only(self):
        services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
        self.assertEqual(
            services["qdrant"]["ports"], ["127.0.0.1:6335:6333", "127.0.0.1:6336:6334"]
        )
        self.assertEqual(services["redis"]["ports"], ["127.0.0.1:6380:6379"])
        self.assertEqual(services["metronix-core"]["environment"]["AUTH_ENABLED"], "true")
