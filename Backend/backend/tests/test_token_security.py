"""Tests for operator/judge env token loading and non-localhost default-token refusal."""

from __future__ import annotations

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import (
    DEFAULT_JUDGE_TOKEN,
    DEFAULT_OPERATOR_TOKEN,
    Settings,
    load_settings,
    validate_token_security,
)
from app.core.errors import UnauthorizedError
from app.dependencies import require_judge, require_operator, resolve_role
from app.main import create_app


class TestTokenSecurity(unittest.TestCase):
    def test_reads_operator_and_judge_tokens_from_env(self) -> None:
        s1 = load_settings(
            env={
                "TWINFORGE_OPERATOR_TOKEN": "prod-op-999",
                "TWINFORGE_JUDGE_TOKEN": "prod-jdg-999",
            }
        )
        self.assertEqual(s1.operator_token, "prod-op-999")
        self.assertEqual(s1.judge_token, "prod-jdg-999")

        s2 = load_settings(
            env={
                "OPERATOR_TOKEN": "alt-op-123",
                "JUDGE_TOKEN": "alt-jdg-456",
            }
        )
        self.assertEqual(s2.operator_token, "alt-op-123")
        self.assertEqual(s2.judge_token, "alt-jdg-456")

    def test_refuses_default_tokens_at_startup_when_non_localhost_configured(self) -> None:
        with self.assertRaises(ValueError) as ctx_lan:
            create_app(Settings(db_path=":memory:", autostart=False, lan_host="192.168.1.50"))
        self.assertIn("localhost", str(ctx_lan.exception).lower())

        with self.assertRaises(ValueError) as ctx_cors:
            create_app(
                Settings(
                    db_path=":memory:",
                    autostart=False,
                    cors_origins=["https://twinforge.example.com"],
                )
            )
        self.assertIn("default", str(ctx_cors.exception).lower())

        # Allowed on non-localhost when non-default tokens are provided
        validate_token_security(
            Settings(
                db_path=":memory:",
                autostart=False,
                lan_host="192.168.1.50",
                operator_token="custom-op-token",
                judge_token="custom-judge-token",
            )
        )

    def test_refuses_default_tokens_on_non_localhost_requests(self) -> None:
        app_default = create_app(Settings(db_path=":memory:", autostart=False))

        # Localhost request succeeds with default dev tokens
        req_local = SimpleNamespace(
            app=app_default,
            headers={"Host": "localhost:5173", "Authorization": f"Bearer {DEFAULT_OPERATOR_TOKEN}"},
            client=SimpleNamespace(host="127.0.0.1"),
        )
        self.assertEqual(require_operator(req_local), "operator")

        # Proxy from localhost over Docker bridge works when Host/Origin say localhost
        req_docker_local = SimpleNamespace(
            app=app_default,
            headers={"Host": "localhost:5173", "X-Forwarded-Host": "localhost:5173", "Authorization": f"Bearer {DEFAULT_JUDGE_TOKEN}"},
            client=SimpleNamespace(host="172.18.0.3"),
        )
        self.assertEqual(require_judge(req_docker_local), "judge")

        # Non-localhost Host, Origin, or external client IP must refuse default tokens
        for bad_headers, bad_ip in (
            ({"Host": "192.168.1.88:5173", "Authorization": f"Bearer {DEFAULT_OPERATOR_TOKEN}"}, "172.18.0.3"),
            ({"Host": "localhost:5173", "Origin": "http://10.0.0.9:5173", "Authorization": f"Bearer {DEFAULT_OPERATOR_TOKEN}"}, "127.0.0.1"),
            ({"Host": "localhost:8000", "X-Forwarded-Host": "pump.example.com", "Authorization": f"Bearer {DEFAULT_JUDGE_TOKEN}"}, "127.0.0.1"),
            ({"Host": "localhost:8000", "Authorization": f"Bearer {DEFAULT_OPERATOR_TOKEN}"}, "203.0.113.45"),
        ):
            req_remote = SimpleNamespace(app=app_default, headers=bad_headers, client=SimpleNamespace(host=bad_ip))
            with self.assertRaises(UnauthorizedError):
                resolve_role(req_remote)

        # Explicit non-default tokens are still accepted from external hosts
        app_custom = create_app(
            Settings(
                db_path=":memory:",
                autostart=False,
                lan_host="192.168.1.88",
                operator_token="custom-op-xyz",
                judge_token="custom-jdg-xyz",
            )
        )
        req_remote_ok = SimpleNamespace(
            app=app_custom,
            headers={"Host": "192.168.1.88:5173", "Authorization": "Bearer custom-op-xyz"},
            client=SimpleNamespace(host="192.168.1.90"),
        )
        self.assertEqual(require_operator(req_remote_ok), "operator")


if __name__ == "__main__":
    unittest.main()
