"""Installed symbol adapter for Willman; no imports from another runtime."""
from willset.protocol import invoke
from willset.store import Store


def settings(uri: str, database: str) -> dict:
    """Invoke an explicit Willset URI using the runner's authenticated OS identity."""
    store=Store(database)
    try:
        return invoke(store,uri)
    finally:
        store.close()


def operations():
    """Willman discovers this manifest through its existing plugin entry point."""
    return {"uri":"willman://operation/willset.settings/v1", "language":"python",
            "symbol":"willset.willman_bridge:settings", "plugin":"willset",
            "description":"Invoke a registered Willset settings URI with OS owner/admin authorization",
            "parameters":{"uri":{"type":"string","required":True},
                          "database":{"type":"string","required":True}}}
