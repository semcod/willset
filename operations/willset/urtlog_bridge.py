"""Optional, fail-open uritime-urtlog bridge for Willset URN settings authority.

Activated strictly when ``URTLOG_STATE_DIR`` is set and ``urtlog`` is importable.
Zero mandatory runtime dependencies. Never logs raw setting values (especially
``secret-ref`` references); emits only URN target, option key, revision, and type
metadata while indexing explicit resource URNs and the Willset URI operation into
``UnifiedRegistry``.
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib
import os
from pathlib import Path
from typing import Any


def resolve_state_dir(explicit: Path | str | None = None) -> Path | None:
    """Return configured urtlog state directory, or None when opt-in is inactive."""
    raw = str(explicit).strip() if explicit is not None else os.environ.get("URTLOG_STATE_DIR", "").strip()
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def _now_us() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1_000_000)


def _slug(value: str, fallback: str = "unknown") -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in value.strip()).strip("-")
    return cleaned or fallback


def _load_urtlog() -> Any | None:
    try:
        return importlib.import_module("urtlog")
    except (ImportError, OSError, AttributeError, RuntimeError):
        return None


def _ensure_willset_operation_registered(urtlog_mod: Any, client: Any) -> None:
    client.registry.upsert(
        urtlog_mod.RegistryEntry(
            entry_id="willset:operation:settings",
            kind="uri",
            address="willman://operation/willset.settings/v1",
            owner="semcod/willset",
            system="willset",
            description="Invoke a registered Willset settings URI with OS owner/admin authorization",
            effects=("write",),
            triggers=("settings", "config", "urn"),
            available=True,
            canonical=True,
            revision="0.1.0",
            metadata={"plugin": "willset", "symbol": "willset.willman_bridge:settings"},
        )
    )


def maybe_emit_definition(
    key: str,
    kind: str,
    description: str = "",
    *,
    state_dir: Path | str | None = None,
    repository: str = "semcod/willset",
) -> dict[str, Any]:
    """Emit a Willset option definition event and register the definitions URN."""
    target_dir = resolve_state_dir(state_dir)
    if target_dir is None:
        return {"emitted": False, "reason": "disabled"}
    urtlog_mod = _load_urtlog()
    if urtlog_mod is None:
        return {"emitted": False, "reason": "urtlog_not_installed"}

    at_us = _now_us()
    event_id = f"willset-def-{_slug(key)}-{at_us}"
    op_uri = f"willset://settings/define/{_slug(key)}"
    registry_urn = "urn:willset:registry:definitions"
    try:
        with urtlog_mod.UrtClient(target_dir, source="willset", repository=repository) as client:
            _ensure_willset_operation_registered(urtlog_mod, client)
            client.registry.register_urn(
                registry_urn,
                owner="semcod/willset",
                system="willset",
                description="Willset typed option definitions registry",
                sensitivity="internal",
                revision="0.1.0",
            )
            record = urtlog_mod.UrtEventRecord(
                event_id=event_id,
                kind="log",
                source="willset",
                urt=urtlog_mod.UrtTime(at_us=at_us),
                uri=urtlog_mod.OperationUri.parse(op_uri),
                inputs=(
                    urtlog_mod.DataRef(
                        urn=registry_urn,
                        role="registry",
                        sensitivity="internal",
                    ),
                ),
                outputs=(
                    urtlog_mod.DataRef(
                        urn=f"urn:willset:definition:{_slug(key)}",
                        role="definition",
                        sensitivity="internal",
                    ),
                ),
                status="succeeded",
                repository=repository,
                actor="willset",
                sensitivity="internal",
                owner_principal="willset",
                run_id=event_id,
                stage="completed",
                log_type="lifecycle",
                summary=f"Defined option {key} ({kind})",
                metadata={"key": key, "kind": kind, "description": description[:200]},
                custody=urtlog_mod.Custody(
                    commissioned_by="willset",
                    executed_by="willset",
                    recipients=("group:ops", "heyasa"),
                ),
            )
            client.store.append(record)
        return {"emitted": True, "event_id": event_id, "uri": op_uri}
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, KeyError):
        return {"emitted": False, "reason": "emit_failed"}


def maybe_emit_setting_mutation(
    target: str,
    key: str,
    revision: int,
    *,
    value_type: str = "unknown",
    state_dir: Path | str | None = None,
    repository: str = "semcod/willset",
) -> dict[str, Any]:
    """Emit a Willset setting mutation event and register the target URN (without raw values)."""
    target_dir = resolve_state_dir(state_dir)
    if target_dir is None:
        return {"emitted": False, "reason": "disabled"}
    urtlog_mod = _load_urtlog()
    if urtlog_mod is None:
        return {"emitted": False, "reason": "urtlog_not_installed"}

    at_us = _now_us()
    event_id = f"willset-set-{_slug(key)}-r{revision}-{at_us}"
    op_uri = f"willset://settings/set/{_slug(key)}"
    try:
        with urtlog_mod.UrtClient(target_dir, source="willset", repository=repository) as client:
            _ensure_willset_operation_registered(urtlog_mod, client)
            if target.startswith("urn:"):
                client.registry.register_urn(
                    target,
                    owner="semcod/willset",
                    system="willset",
                    description=f"Willset configured target resource (key={key}, rev={revision})",
                    sensitivity="internal",
                    revision=f"rev-{revision}",
                    metadata={"last_key": key, "revision": revision},
                )
            record = urtlog_mod.UrtEventRecord(
                event_id=event_id,
                kind="log",
                source="willset",
                urt=urtlog_mod.UrtTime(at_us=at_us),
                uri=urtlog_mod.OperationUri.parse(op_uri),
                inputs=(
                    urtlog_mod.DataRef(
                        urn=target,
                        role="target",
                        sensitivity="internal",
                    ),
                ),
                outputs=(
                    urtlog_mod.DataRef(
                        urn=f"{target}:key:{_slug(key)}:rev:{revision}",
                        role="setting-revision",
                        sensitivity="internal",
                    ),
                ),
                status="succeeded",
                repository=repository,
                actor="willset",
                sensitivity="internal",
                owner_principal="willset",
                run_id=event_id,
                stage="completed",
                log_type="lifecycle",
                summary=f"Set {key} on {target} -> rev {revision}",
                metadata={
                    "target": target,
                    "key": key,
                    "revision": revision,
                    "value_type": value_type,
                    "value_redacted": True,
                },
                custody=urtlog_mod.Custody(
                    commissioned_by="willset",
                    executed_by="willset",
                    recipients=("group:ops", "heyasa"),
                ),
            )
            client.store.append(record)
        return {"emitted": True, "event_id": event_id, "uri": op_uri, "target": target}
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, KeyError):
        return {"emitted": False, "reason": "emit_failed"}
