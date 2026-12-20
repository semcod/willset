"""Tests for optional WillSet ApiFit CLI preview profile and offline wheel contract."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from willset import apifit_ask

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_ENDPOINTS = {
    "willset.version",
    "willset.list",
    "willset.history",
    "willset.verify",
    "willset.get",
}
FORBIDDEN_TOKENS = {
    "init",
    "define",
    "set",
    "sql",
    "invoke",
    "worker",
    "task",
    "serve",
    "--write",
    "--db",
}


def test_registry_exposes_only_read_only_cli_endpoints() -> None:
    doc = apifit_ask.registry()
    assert doc["schema"] == "wellmanifest.api-registry/v1"
    endpoints = doc["endpoints"]
    assert {ep["id"] for ep in endpoints} == EXPECTED_ENDPOINTS
    for ep in endpoints:
        assert ep["service"] == "willset"
        assert ep["protocol"] == "cli"
        assert ep["readOnly"] is True
        assert ep["effects"] == ["read"]
        assert ep["requiresConfirmation"] is False
        assert ep["cli"]["binary"] == "willset"
        template_tokens = set(ep["cli"]["commandTemplate"].split())
        assert not (template_tokens & FORBIDDEN_TOKENS)


def test_apifit_requirements_pins_private_wheel_offline() -> None:
    req = (REPO_ROOT / "operations" / "tests" / "apifit" / "requirements.txt").read_text(encoding="utf-8")
    lines = [line.strip() for line in req.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    assert "--no-index" in lines
    assert "apifit==0.4.1" in lines


def test_missing_apifit_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _missing(_name: str):
        raise ModuleNotFoundError("No module named 'apifit.ask'", name="apifit.ask")

    monkeypatch.setattr(apifit_ask, "import_module", _missing)
    with pytest.raises(ValueError, match="operations/tests/apifit/requirements\\.txt"):
        apifit_ask.preview("show willset version")
    assert apifit_ask.main(["show willset version"]) == 2
    assert "operations/tests/apifit/requirements.txt" in capsys.readouterr().err


@pytest.mark.parametrize(
    "fake_result",
    [
        {"schema": "apifit/ask/v1", "operation": "willset.version", "argv": ["willset", "--version"], "executed": True},
        {"schema": "apifit/ask/v2", "operation": "willset.version", "argv": ["willset", "--version"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.set", "argv": ["willset", "set", "svc", "k", "1"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.sql", "argv": ["willset", "sql", "SELECT 1", "--write"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.serve", "argv": ["willset", "serve", "--socket", "s.sock"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.invoke", "argv": ["willset", "invoke", "urn:x"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.list", "argv": ["willset", "--db", "other.sqlite", "list"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.get", "argv": ["willset", "get", "../secret", "timeout"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.get", "argv": ["willset", "get", "svc", "--db"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.get", "argv": ["willset", "get", "--write", "timeout"], "executed": False},
        {"schema": "apifit/ask/v1", "operation": "willset.version", "argv": ["rm", "-rf", "/"], "executed": False},
    ],
)
def test_preview_rejects_tampered_results(monkeypatch: pytest.MonkeyPatch, fake_result: dict) -> None:
    monkeypatch.setattr(apifit_ask, "_load_apifit_ask", lambda: SimpleNamespace(ask=lambda prompt, reg: fake_result))
    with pytest.raises(ValueError, match="Invalid ApiFit query preview"):
        apifit_ask.preview("show willset version")


def test_live_apifit_preview_round_trip(capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip("apifit.ask")
    from apifit.mapping import Incompatible

    cases = [
        ("show willset version", "willset.version", ["willset", "--version"]),
        ("pokaż wersję willset", "willset.version", ["willset", "--version"]),
        ("list willset definitions", "willset.list", ["willset", "list"]),
        ("pokaż definicje willset", "willset.list", ["willset", "list"]),
        ("show willset history", "willset.history", ["willset", "history"]),
        ("pokaż historię audytu willset", "willset.history", ["willset", "history"]),
        ("verify willset audit chain", "willset.verify", ["willset", "verify"]),
        ("zweryfikuj łańcuch audytu willset", "willset.verify", ["willset", "verify"]),
        ("get willset setting service.api key timeout", "willset.get", ["willset", "get", "service.api", "timeout"]),
        (
            "pobierz ustawienie willset service.api klucz timeout",
            "willset.get",
            ["willset", "get", "service.api", "timeout"],
        ),
    ]
    for prompt, expected_op, expected_argv in cases:
        out = apifit_ask.preview(prompt)
        assert out == {
            "schema": "willset.ask/v1",
            "operation": expected_op,
            "argv": expected_argv,
            "executed": False,
        }

    with pytest.raises(Incompatible):
        apifit_ask.preview("willset set target key 1")

    assert apifit_ask.main(["show willset version"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["operation"] == "willset.version"
    assert payload["executed"] is False
