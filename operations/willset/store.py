"""One SQLite authority boundary for all settings transports."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import stat
from urllib.parse import quote


class ContractError(ValueError):
    """Rejected before an effect can be committed."""


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


GENESIS = bytes(32)
REGISTRY = "urn:willset:registry:definitions"
DEFINITION_AUDIT = """INSERT INTO audit(at,uid,target,key,old_json,new_json,revision,event_hash)
 SELECT at,actor_uid(),?1,?2,NULL,?3,0,audit_hash(previous,at,actor_uid(),?1,?2,NULL,?3,0)
 FROM (SELECT strftime('%Y-%m-%dT%H:%M:%fZ','now') AS at,(SELECT event_hash FROM audit ORDER BY sequence DESC LIMIT 1) AS previous)"""


_canonical = json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode


def audit_hash(previous, at, uid, target, key, old_json, new_json, revision):
    """Link of the audit hash chain: sha256 of the compact JSON array
    [previousHash hex, at, uid, target, key, old_json, new_json, revision].
    The previous link fixes the order, so the sequence number is not hashed."""
    return hashlib.sha256(_canonical([(previous or GENESIS).hex(), at, uid, target, key,
                                      old_json, new_json, revision]).encode()).digest()


def target_ok(target):
    if not isinstance(target, str) or not re.fullmatch(r"urn:[A-Za-z0-9][A-Za-z0-9:._/-]*", target):
        raise ContractError("WSET-TARGET: expected an explicit resource URN")
    return 1


class Store:
    def __init__(self, path, *, create=False, readonly=False):
        self.path = Path(path).absolute()
        self.uid = os.geteuid()
        self.readonly = readonly
        # No symlink component may redirect a privileged database access.
        for part in [*reversed(self.path.parents), self.path]:
            if part.is_symlink():
                raise ContractError("WSET-PATH: symlink database paths are rejected")
        if create:
            self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        parent = self.path.parent.stat()
        if parent.st_uid not in (0, self.uid) or stat.S_IMODE(parent.st_mode) & 0o022:
            raise ContractError("WSET-PATH: database directory must have trusted ownership and no group/world write access")
        if create:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        info = self.path.stat()
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
            raise ContractError("WSET-PATH: database must be a regular private file (0600)")
        self.owner = info.st_uid
        self.connection = sqlite3.connect(f"file:{quote(str(self.path))}?mode={'ro' if readonly else 'rw'}", uri=True, timeout=5)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        try:
            self.connection.execute("PRAGMA synchronous=FULL")
            self.connection.create_function("actor_uid", 0, lambda: self.uid)
            self.connection.create_function("require_admin", 0, self.require_admin)
            self.connection.create_function("validate_value", 2, self.validate_value)
            self.connection.create_function("validate_target", 1, target_ok)
            self.connection.create_function("audit_hash", 8, audit_hash, deterministic=True)
            if create:
                self.connection.executescript(Path(__file__).with_name("schema.sql").read_text())
            version = self.connection.execute("PRAGMA user_version").fetchone()[0]
            if version == 1 and not readonly:
                self.migrate_chain()
            elif version not in (1, 2):
                self.close()
                raise ContractError("WSET-SCHEMA: unsupported database version")
        finally:
            if self.readonly:
                self.connection.execute("PRAGMA synchronous=NORMAL")

    def _exec_ddl(self, statement):
        self.connection.execute(statement)

    def migrate_chain(self):
        """Schema 1 -> 2: hash-chain the existing audit history, then make it append-only."""
        self.require_admin()
        add_column, rest = Path(__file__).with_name("chain.sql").read_text().split("-- willset:backfill", 1)
        statements, pending = [], ""
        for line in rest.splitlines(keepends=True)[1:]:
            pending += line
            if sqlite3.complete_statement(pending):
                statements.append(pending); pending = ""
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            if self.connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                return  # another process migrated first
            self.connection.execute(add_column)
            previous = None
            audit_rows = self.connection.execute("SELECT * FROM audit ORDER BY sequence").fetchall()
            updates = []
            for row in audit_rows:
                previous = audit_hash(previous, *tuple(row)[1:8])
                updates.append((previous, row[0]))
            self.connection.executemany("UPDATE audit SET event_hash=? WHERE sequence=?", updates)
            for statement in statements:
                self._exec_ddl(statement)

    def close(self):
        self.connection.close()

    def require_admin(self):
        if self.readonly or self.uid not in (0, self.owner):
            raise PermissionError("WSET-AUTH: only root or this database's OS owner may mutate settings")
        return 1

    def validate_value(self, key, payload):
        row = self.connection.execute("SELECT kind FROM definitions WHERE key=?", (key,)).fetchone()
        if row is None:
            raise ContractError("WSET-OPTION: register the option before setting it")
        value = json.loads(payload, parse_constant=lambda _: (_ for _ in ()).throw(ContractError("WSET-TYPE: nonfinite JSON")))
        kind = row[0]
        valid = {"boolean": type(value) is bool, "integer": type(value) is int,
                 "number": type(value) in (int, float) and (type(value) is int or math.isfinite(value)),
                 "string": isinstance(value, str), "object": isinstance(value, dict),
                 "array": isinstance(value, list), "null": value is None,
                 "secret-ref": isinstance(value, str) and bool(re.fullmatch(r"urn:secret:[A-Za-z0-9:._/-]+", value))}
        if not valid.get(kind, False):
            raise ContractError(f"WSET-TYPE: {key} requires {kind}")
        return 1

    def define(self, key, kind, default, description=""):
        self.require_admin()
        if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]*", key):
            raise ContractError("WSET-OPTION: invalid option key")
        if kind not in {"boolean", "integer", "number", "string", "object", "array", "null", "secret-ref"}:
            raise ContractError("WSET-TYPE: unsupported type")
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            existing = self.connection.execute("SELECT * FROM definitions WHERE key=?",(key,)).fetchone()
            if existing is not None:
                self.validate_value(key,encode(default))
                if existing['kind'] != kind or json.loads(existing['default_json']) != default or existing['description'] != description:
                    raise ContractError("WSET-OPTION: definition is immutable; register a new key for changes")
                return {"key":key,"type":kind,"default":default,"description":description}
            self.connection.execute("INSERT INTO definitions VALUES(?,?,?,?)", (key,kind,encode(default),description))
            self.validate_value(key, encode(default))
            self.connection.execute(DEFINITION_AUDIT,(REGISTRY,key,
                                     encode({"type":kind,"default":default,"description":description})))
        try:
            from .urtlog_bridge import maybe_emit_definition

            maybe_emit_definition(key, kind, description)
        except Exception:
            pass
        return {"key":key,"type":kind,"default":default,"description":description}

    def get(self, target, key):
        target_ok(target)
        definition = self.connection.execute("SELECT * FROM definitions WHERE key=?",(key,)).fetchone()
        if definition is None:
            raise ContractError("WSET-OPTION: unknown option")
        row = self.connection.execute("SELECT * FROM stored_values WHERE target=? AND key=?",(target,key)).fetchone()
        return {"target":target,"key":key,"value":json.loads(row['value_json'] if row else definition['default_json']),
                "revision":row['revision'] if row else 0,"default":row is None}

    def set(self, target, key, value, expected_revision):
        self.require_admin()
        target_ok(target)
        if type(expected_revision) is not int or expected_revision < 0:
            raise ContractError("WSET-REVISION: nonnegative integer required")
        payload = encode(value)
        self.validate_value(key,payload)
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            if expected_revision == 0:
                self.connection.execute("INSERT INTO settings(target,key,value_json,expected_revision) VALUES(?,?,?,0)",(target,key,payload))
            else:
                row = self.get(target,key)
                if row['revision'] != expected_revision:
                    raise ContractError("WSET-REVISION: stale revision")
                self.connection.execute("UPDATE settings SET value_json=?,expected_revision=? WHERE target=? AND key=?",(payload,expected_revision,target,key))
            result = self.get(target,key)
        try:
            from .urtlog_bridge import maybe_emit_setting_mutation

            maybe_emit_setting_mutation(
                target,
                key,
                int(result["revision"]),
                value_type=type(value).__name__,
            )
        except Exception:
            pass
        return result

    def sql(self, statement, params=(), *, write=False):
        if write:
            self.require_admin()
        allowed_triggers = {"settings_insert", "settings_update"}
        # SQL cannot change authority, schema, revision or history outside audited triggers.
        def authorize(action, table, column, database, source):
            if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION:
                return sqlite3.SQLITE_DENY if (column or "").lower() in {"load_extension", "readfile", "writefile"} else sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_TRANSACTION:
                return sqlite3.SQLITE_OK
            if write and action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE):
                if table == "settings" or (source in allowed_triggers and table in {"stored_values","audit"}):
                    return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        self.connection.set_authorizer(authorize)
        try:
            with self.connection:
                cursor=self.connection.execute(statement,params)
                return [dict(row) for row in cursor.fetchall()] if cursor.description else {"ok":True}
        finally:
            self.connection.set_authorizer(None)

    def verify(self):
        """Recompute the audit hash chain and replay it against definitions and stored values."""
        problems = []
        if self.connection.execute("PRAGMA user_version").fetchone()[0] < 2:
            return {"ok": False, "records": 0, "head": None,
                    "problems": ["WSET-AUDIT-CHAIN: schema 1 has no audit chain; open the database writable once to migrate"]}
        previous, records, latest, defined = None, 0, {}, {}
        audit_rows = self.connection.execute("SELECT * FROM audit ORDER BY sequence").fetchall()
        definition_rows = self.connection.execute("SELECT * FROM definitions").fetchall()
        stored_rows = self.connection.execute("SELECT * FROM stored_values").fetchall()
        for row in audit_rows:
            records += 1
            sequence, target, key, old_json, new_json, revision, link = (row["sequence"], row["target"], row["key"],
                                                                         row["old_json"], row["new_json"], row["revision"], row["event_hash"])
            if link is None:
                problems.append(f"WSET-AUDIT-CHAIN: sequence {sequence} has no chain link")
            elif link != audit_hash(previous, *tuple(row)[1:8]):
                problems.append(f"WSET-AUDIT-CHAIN: sequence {sequence} does not match its hash")
            previous = link if link is not None else previous
            if target == REGISTRY:
                defined[key] = json.loads(new_json)
                continue
            before = latest.get((target, key))
            if revision != (before[1] + 1 if before else 1) or old_json != (before[0] if before else None):
                problems.append(f"WSET-AUDIT-REPLAY: sequence {sequence} does not follow revision {before[1] if before else 0} of {target} {key}")
            latest[(target, key)] = (new_json, revision)
        for row in definition_rows:
            expected = {"type": row["kind"], "default": json.loads(row["default_json"]), "description": row["description"]}
            if defined.pop(row["key"], None) != expected:
                problems.append(f"WSET-AUDIT-REPLAY: definition {row['key']} differs from its audit record")
        problems += [f"WSET-AUDIT-REPLAY: audited definition {key} is missing" for key in defined]
        for row in stored_rows:
            if latest.pop((row["target"], row["key"]), None) != (row["value_json"], row["revision"]):
                problems.append(f"WSET-AUDIT-REPLAY: value {row['target']} {row['key']} differs from its history")
        problems += [f"WSET-AUDIT-REPLAY: audited value {target} {key} is missing" for target, key in latest]
        return {"ok": not problems, "records": records, "head": previous.hex() if previous else None, "problems": problems[:100]}
