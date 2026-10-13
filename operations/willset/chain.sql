ALTER TABLE audit ADD COLUMN event_hash BLOB CHECK(event_hash IS NULL OR length(event_hash)=32);
-- willset:backfill (the migration links every existing record here, in sequence order)
CREATE TRIGGER audit_requires_link BEFORE INSERT ON audit WHEN NEW.event_hash IS NULL BEGIN
 SELECT RAISE(ABORT,'WSET-AUDIT: every audit record must carry its hash-chain link');
END;
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit BEGIN
 SELECT RAISE(ABORT,'WSET-AUDIT: history is append-only');
END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit BEGIN
 SELECT RAISE(ABORT,'WSET-AUDIT: history is append-only');
END;
DROP TRIGGER settings_insert;
CREATE TRIGGER settings_insert INSTEAD OF INSERT ON settings BEGIN
 SELECT require_admin();
 SELECT validate_value(NEW.key,NEW.value_json);
 SELECT validate_target(NEW.target);
 SELECT CASE WHEN NEW.expected_revision IS NOT 0 THEN RAISE(ABORT,'WSET-REVISION: insert requires expected_revision=0') END;
 SELECT CASE WHEN EXISTS(SELECT 1 FROM stored_values WHERE target=NEW.target AND key=NEW.key)
 THEN RAISE(ABORT,'WSET-REVISION: value already exists') END;
 INSERT INTO stored_values VALUES(NEW.target,NEW.key,NEW.value_json,1);
 INSERT INTO audit(at,uid,target,key,old_json,new_json,revision,event_hash) VALUES(
  strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),NEW.target,NEW.key,NULL,NEW.value_json,1,
  audit_hash((SELECT event_hash FROM audit ORDER BY sequence DESC LIMIT 1),
   strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),NEW.target,NEW.key,NULL,NEW.value_json,1));
END;
DROP TRIGGER settings_update;
CREATE TRIGGER settings_update INSTEAD OF UPDATE ON settings BEGIN
 SELECT require_admin();
 SELECT CASE WHEN NEW.target IS NOT OLD.target OR NEW.key IS NOT OLD.key OR NEW.revision IS NOT OLD.revision
 THEN RAISE(ABORT,'WSET-CONTRACT: identity and revision are immutable') END;
 SELECT CASE WHEN NEW.expected_revision IS NOT OLD.revision THEN RAISE(ABORT,'WSET-REVISION: stale or missing expected_revision') END;
 SELECT validate_value(NEW.key,NEW.value_json);
 UPDATE stored_values SET value_json=NEW.value_json,revision=OLD.revision+1 WHERE target=OLD.target AND key=OLD.key;
 INSERT INTO audit(at,uid,target,key,old_json,new_json,revision,event_hash) VALUES(
  strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),OLD.target,OLD.key,OLD.value_json,NEW.value_json,OLD.revision+1,
  audit_hash((SELECT event_hash FROM audit ORDER BY sequence DESC LIMIT 1),
   strftime('%Y-%m-%dT%H:%M:%fZ','now'),actor_uid(),OLD.target,OLD.key,OLD.value_json,NEW.value_json,OLD.revision+1));
END;
PRAGMA user_version=2;
