"""Tests for the opt-in uritime-urtlog bridge in Willset."""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
from unittest import mock

import pytest

from willset.store import Store
from willset.urtlog_bridge import (
    maybe_emit_definition,
    maybe_emit_setting_mutation,
    resolve_state_dir,
)


def test_bridge_inactive_when_env_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("URTLOG_STATE_DIR", raising=False)
    assert resolve_state_dir() is None
    assert maybe_emit_definition("app.mode", "string") == {"emitted": False, "reason": "disabled"}
    assert maybe_emit_setting_mutation("urn:heyasa:service:demo", "app.mode", 1) == {
        "emitted": False,
        "reason": "disabled",
    }


def test_bridge_fail_open_when_urtlog_missing(tmp_path: Path) -> None:
    with mock.patch("willset.urtlog_bridge.importlib.import_module", side_effect=ImportError("no urtlog")):
        res = maybe_emit_setting_mutation(
            "urn:heyasa:service:demo",
            "app.mode",
            1,
            state_dir=tmp_path / "state",
        )
    assert res == {"emitted": False, "reason": "urtlog_not_installed"}


@pytest.mark.skipif(importlib.util.find_spec("urtlog") is None, reason="optional uritime-urtlog not installed")
def test_store_define_and_set_emit_urtlog_and_register_urn(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    state_dir = tmp_path / "urtlog-state"
    monkeypatch.setenv("URTLOG_STATE_DIR", str(state_dir))

    db_dir = tmp_path / "private"
    db_dir.mkdir(mode=0o700)
    store = Store(db_dir / "willset.sqlite3", create=True)
    try:
        store.define("runtime.parallelism", "integer", 2, "Worker count")
        res = store.set("urn:heyasa:service:worker-pool", "runtime.parallelism", 8, 0)
        assert res["revision"] == 1
        assert store.verify()["ok"] is True
    finally:
        store.close()

    urtlog_mod = importlib.import_module("urtlog")
    ctx = urtlog_mod.AccessContext(
        "heyasa",
        roles=frozenset({"assistant"}),
        groups=frozenset({"ops"}),
        max_sensitivity="internal",
    )
    with urtlog_mod.UrtClient(state_dir, source="willset", repository="semcod/willset") as client:
        events = client.store.query(ctx, source="willset", op_prefix="op/willset/settings/")
        assert len(events) == 2
        set_events = [e for e in events if str(e.get("event_id") or "").startswith("willset-set-")]
        assert len(set_events) == 1
        assert set_events[0]["metadata"]["value_redacted"] is True
        assert "8" not in set_events[0]["summary"]

        urns = client.registry.search(ctx, kind="urn", system="willset")
        urn_addresses = {row["address"] for row in urns}
        assert "urn:heyasa:service:worker-pool" in urn_addresses
        assert "urn:willset:registry:definitions" in urn_addresses

        uris = client.registry.search(ctx, kind="uri", system="willset")
        assert any(row["address"] == "willman://operation/willset.settings/v1" for row in uris)
