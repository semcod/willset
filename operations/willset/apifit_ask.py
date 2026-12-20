"""Translate bounded read-only requests into inert WillSet CLI previews."""

from __future__ import annotations

import argparse
from importlib import import_module
import json
import re
import sys
from typing import Any

_INVALID_PREVIEW = "Invalid ApiFit query preview"
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._:/-]+$")
_FIXED_COMMANDS = {
    "willset.version": ["willset", "--version"],
    "willset.list": ["willset", "list"],
    "willset.history": ["willset", "history"],
    "willset.verify": ["willset", "verify"],
}


def _endpoint(
    op_id: str,
    title: str,
    template: str,
    pl: list[str],
    en: list[str],
    parameters: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": op_id,
        "service": "willset",
        "title": title,
        "protocol": "cli",
        "readOnly": True,
        "effects": ["read"],
        "requiresConfirmation": False,
        "cli": {
            "binary": "willset",
            "commandTemplate": template,
        },
        "parameters": parameters or [],
        "nlIntents": [
            {"lang": "pl", "phrases": pl},
            {"lang": "en", "phrases": en},
        ],
    }


def registry() -> dict[str, Any]:
    """Expose only read-only CLI endpoints conforming to `wellmanifest.api-registry/v1`."""
    return {
        "schema": "wellmanifest.api-registry/v1",
        "version": "1.0.0",
        "services": [{"id": "willset", "name": "WillSet", "protocol": "cli"}],
        "endpoints": [
            _endpoint(
                "willset.version",
                "version",
                "willset --version",
                ["pokaż wersję willset", "wersja willset"],
                ["show willset version", "willset version"],
            ),
            _endpoint(
                "willset.list",
                "list",
                "willset list",
                ["pokaż definicje willset", "lista ustawień willset"],
                ["list willset definitions", "show willset settings"],
            ),
            _endpoint(
                "willset.history",
                "history",
                "willset history",
                ["pokaż historię audytu willset", "historia willset"],
                ["show willset history", "show willset audit history"],
            ),
            _endpoint(
                "willset.verify",
                "verify",
                "willset verify",
                ["zweryfikuj łańcuch audytu willset", "sprawdź integralność willset"],
                ["verify willset audit chain", "check willset integrity"],
            ),
            _endpoint(
                "willset.get",
                "get",
                "willset get {target} {key}",
                ["pobierz ustawienie willset {target} klucz {key}"],
                ["get willset setting {target} key {key}"],
                [
                    {"name": "target", "location": "arg", "type": "string", "required": True},
                    {"name": "key", "location": "arg", "type": "string", "required": True},
                ],
            ),
        ],
    }


def _load_apifit_ask() -> Any:
    """Import optional `apifit.ask`, failing closed when the package is absent."""
    try:
        return import_module("apifit.ask")
    except ModuleNotFoundError as exc:
        if exc.name not in ("apifit", "apifit.ask"):
            raise
        raise ValueError(
            "ask requires the optional ApiFit wheel (operations/tests/apifit/requirements.txt)"
        ) from exc


def _require_token(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value.startswith("-")
        or not _SAFE_TOKEN_RE.fullmatch(value)
        or ".." in value.replace("\\", "/").split("/")
    ):
        raise ValueError(_INVALID_PREVIEW)
    return value


def _validate_argv(operation: str, argv: Any) -> list[str]:
    if not isinstance(argv, list) or not all(isinstance(part, str) for part in argv):
        raise ValueError(_INVALID_PREVIEW)
    if operation in _FIXED_COMMANDS:
        if argv != _FIXED_COMMANDS[operation]:
            raise ValueError(_INVALID_PREVIEW)
        return list(argv)
    if operation == "willset.get":
        if len(argv) != 4 or argv[:2] != ["willset", "get"]:
            raise ValueError(_INVALID_PREVIEW)
        return ["willset", "get", _require_token(argv[2]), _require_token(argv[3])]
    raise ValueError(_INVALID_PREVIEW)


def preview(prompt: str) -> dict[str, Any]:
    """Compile a Polish or English read-only request into an inert preview without executing it."""
    api = _load_apifit_ask()
    result = api.ask(prompt, registry())
    if (
        not isinstance(result, dict)
        or result.get("schema") != "apifit/ask/v1"
        or result.get("executed") is not False
    ):
        raise ValueError(_INVALID_PREVIEW)
    operation = result.get("operation")
    if not isinstance(operation, str):
        raise ValueError(_INVALID_PREVIEW)
    argv = _validate_argv(operation, result.get("argv"))
    return {
        "schema": "willset.ask/v1",
        "operation": operation,
        "argv": argv,
        "executed": False,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint printing a single inert `willset.ask/v1` JSON preview."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "prompt",
        help="e.g. 'show willset version' or 'pokaż wersję willset'",
    )
    try:
        result = preview(parser.parse_args(argv).prompt)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
