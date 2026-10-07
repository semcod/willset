PRAGMA journal_mode=WAL;
PRAGMA user_version=1;
CREATE TABLE definitions (
 key TEXT PRIMARY KEY, kind TEXT NOT NULL, default_json TEXT NOT NULL,
 description TEXT NOT NULL
);
CREATE TABLE stored_values (
 target TEXT NOT NULL, key TEXT NOT NULL REFERENCES definitions(key),
 value_json TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
 PRIMARY KEY(target,key)
);
CREATE TABLE audit (
 sequence INTEGER PRIMARY KEY, at TEXT NOT NULL, uid INTEGER NOT NULL,
 target TEXT NOT NULL, key TEXT NOT NULL, old_json TEXT, new_json TEXT,
 revision INTEGER NOT NULL
);
CREATE VIEW settings AS
 SELECT target,key,value_json,revision,NULL AS expected_revision FROM stored_values;
CREATE TRIGGER settings_insert INSTEAD OF INSERT ON settings BEGIN
 SELECT require_admin();
 SELECT validate_value(NEW.key,NEW.value_json);
 SELECT validate_target(NEW.target);
 SELECT CASE WHEN NEW.expected_revision IS NOT 0 THEN RAISE(ABORT,'WSET-REVISION: insert requires expected_revision=0') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM stored_values WHERE target=NEW.target AND key=NEW.key)
 THEN RAISE(ABORT,'WSET-REVISION: value already exists') END;
 INSERT INTO stored_values VALUES(NEW.target,NEW.key,NEW.value_json,1);
 INSERT INTO audit VALUES(NULL,strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),NEW.target,NEW.key,NULL,NEW.value_json,1);
END;
CREATE TRIGGER settings_update INSTEAD OF UPDATE ON settings BEGIN
 SELECT require_admin();
 SELECT CASE WHEN NEW.target IS NOT OLD.target OR NEW.key IS NOT OLD.key OR NEW.revision IS NOT OLD.revision
 THEN RAISE(ABORT,'WSET-CONTRACT: identity and revision are immutable') END;
 SELECT CASE WHEN NEW.expected_revision IS NOT OLD.revision THEN RAISE(ABORT,'WSET-REVISION: stale or missing expected_revision') END;
 SELECT validate_value(NEW.key,NEW.value_json);
 UPDATE stored_values SET value_json=NEW.value_json,revision=OLD.revision+1 WHERE target=OLD.target AND key=OLD.key;
 INSERT INTO audit VALUES(NULL,strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),OLD.target,OLD.key,OLD.value_json,NEW.value_json,OLD.revision+1);
END;
CREATE TRIGGER settings_delete INSTEAD OF DELETE ON settings BEGIN
 SELECT RAISE(ABORT,'WSET-CONTRACT: reset by setting the declared default; deletion would erase revision history');
END;
