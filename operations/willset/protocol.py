"""Canonical URI dispatch and authenticated local Dockuri IPC."""
import json
import os
from pathlib import Path
import socket
import stat
import struct
import time
from urllib.parse import parse_qsl, urlsplit

from .store import ContractError, encode


PROCEDURES = {
    "willset.get": ("get", {"target", "key"}),
    "willset.set": ("set", {"target", "key", "value", "expected_revision"}),
    "willset.define": ("define", {"key", "kind", "default", "description"}),
}


def invoke(store, uri):
    parts = urlsplit(uri)
    if parts.scheme != "willset" or parts.netloc != "settings" or parts.fragment:
        raise ContractError("WSET-URI: expected willset://settings/<action>")
    action = parts.path.removeprefix("/")
    if "willset."+action not in PROCEDURES:
        raise ContractError("WSET-URI: unknown action")
    pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    args = dict(pairs)
    if len(args) != len(pairs):
        raise ContractError("WSET-URI: duplicate argument")
    for key in ("value", "default", "expected_revision"):
        if key in args:
            args[key] = json.loads(args[key])
    return dispatch(store, "willset."+action, args)


def dispatch(store, proc, args):
    if proc == "system.ping":
        if args:
            raise ContractError("WSET-CONTRACT: ping takes no arguments")
        return {"pong": True}
    if proc not in PROCEDURES or not isinstance(args, dict):
        raise ContractError("WSET-CONTRACT: unknown procedure or invalid args")
    method, fields = PROCEDURES[proc]
    if set(args) - fields:
        raise ContractError("WSET-CONTRACT: unknown argument; authority cannot be supplied in payload")
    return getattr(store, method)(**args)


def frame(store, request):
    started = time.perf_counter_ns()
    identifier = request.get("id") if isinstance(request, dict) else None
    try:
        if not isinstance(request, dict) or set(request)-{"id","proc","args","ctx","shm"}:
            raise ContractError("WSET-CONTRACT: invalid Dockuri request")
        if not isinstance(identifier,str) or not identifier:
            raise ContractError("WSET-CONTRACT: nonempty request id required")
        if request.get("shm") is not None:
            raise ContractError("WSET-CONTRACT: settings do not accept shared-memory payloads")
        result = dispatch(store, request.get("proc"),request.get("args",{}))
        error = None
    except (ValueError, TypeError, PermissionError, KeyError, OSError) as exc:
        result, error = None, {"code":"WSET-CONTRACT","message":str(exc)}
    except Exception as exc:
        # SQLite rejects stale revisions, type violations and unauthorized SQL.
        import sqlite3
        if not isinstance(exc,sqlite3.Error):
            raise
        result, error = None, {"code":"WSET-DATABASE","message":str(exc)}
    return {"id":identifier,"ok":error is None,"result":result,"error":error,
            "metrics":{"duration_us":(time.perf_counter_ns()-started)//1000}}


def stream(store, reader, writer):
    while True:
        line=reader.readline(65537)
        if not line:
            return
        if len(line)>65536:
            writer.write(encode({"ok":False,"error":{"code":"WSET-SIZE"}})+"\n");writer.flush()
            return
        try:
            request=json.loads(line)
        except ValueError:
            request=None
        writer.write(encode(frame(store,request))+"\n");writer.flush()


ACCEPT_SECONDS = 0.5


def serve(store, path, stopping=()):
    """Private Linux UDS: peer UID, never caller-supplied ctx, grants access.

    A signal handler adds an item to ``stopping`` before it raises. Python drops
    an exception raised while it closes a connection's files, and a signal can
    arrive just before accept() blocks; the item still ends the loop.
    """
    path=Path(path).absolute()
    if not hasattr(socket,"SO_PEERCRED"):
        raise ContractError("WSET-AUTH: peer credentials unavailable")
    if len(os.fsencode(path))>100:
        raise ContractError("WSET-PATH: Unix socket path too long")
    for part in [*reversed(path.parents),path]:
        if part.is_symlink():
            raise ContractError("WSET-PATH: symlink socket paths rejected")
    info=path.parent.stat()
    if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)&0o077:
        raise ContractError("WSET-PATH: socket parent must be owned private directory (0700)")
    listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    bound=False
    inode=None
    try:
        listener.bind(str(path));bound=True
        os.chmod(path,0o600)
        inode=path.stat().st_ino
        listener.listen(16)
        listener.settimeout(ACCEPT_SECONDS)
        while not stopping:
            try:
                connection,_=listener.accept()
            except TimeoutError:
                continue
            with connection:
                connection.settimeout(5)
                _,uid,_=struct.unpack("3i",connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid not in (0,store.owner):
                    continue
                previous_uid=store.uid
                store.uid=uid
                try:
                    with connection.makefile("r",encoding="utf-8") as reader,connection.makefile("w",encoding="utf-8") as writer:
                        stream(store,reader,writer)
                except (OSError,UnicodeError):
                    continue
                finally:
                    store.uid=previous_uid
        raise KeyboardInterrupt()
    finally:
        listener.close()
        if bound and inode is not None and path.exists() and path.stat().st_ino==inode:
            path.unlink()
