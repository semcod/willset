import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import pytest
from willset.store import Store
from willset.cli import main

TARGET="urn:willset:system:test"


@pytest.fixture
def store(tmp_path):
    s=Store(tmp_path/'settings.sqlite',create=True)
    s.define('chrome.restore_tabs','boolean',True)
    s.set(TARGET,'chrome.restore_tabs',False,0)
    s.set(TARGET,'chrome.restore_tabs',True,1)
    yield s
    s.close()


def raw(store):
    """A connection with file access but without willset's authorizer, as an operator or attacker would have."""
    return sqlite3.connect(store.path,isolation_level=None)


def test_new_database_is_chained_and_verifies(store):
    assert store.connection.execute('PRAGMA user_version').fetchone()[0]==2
    report=store.verify()
    assert report['ok'] and report['records']==3 and len(report['head'])==64
    assert store.sql('SELECT count(*) AS n FROM audit WHERE length(event_hash)=32')[0]['n']==3


@pytest.mark.parametrize('statement,message',[("UPDATE audit SET new_json='false' WHERE revision=2",'append-only'),
                                              ('DELETE FROM audit WHERE revision=2','append-only'),
                                              ('UPDATE audit SET event_hash=zeroblob(32)','append-only'),
                                              ("INSERT INTO audit VALUES(NULL,'t',0,'urn:x','k',NULL,'1',1,NULL)",'hash-chain link')])
def test_history_is_append_only_even_without_the_authorizer(store,statement,message):
    with raw(store) as db, pytest.raises(sqlite3.IntegrityError,match=message):
        db.execute(statement)
    assert store.verify()['ok']


def test_verify_detects_rewritten_history(store,capsys):
    db=raw(store)
    db.execute('DROP TRIGGER audit_no_update')
    db.execute("UPDATE audit SET new_json='false', uid=0 WHERE revision=2")
    db.execute("UPDATE stored_values SET value_json='false'")
    db.close()
    report=store.verify()
    assert not report['ok'] and any('sequence 3 does not match its hash' in p for p in report['problems'])
    assert main(['--db',str(store.path),'verify'])==1
    assert json.loads(capsys.readouterr().out)['ok'] is False


def test_verify_detects_an_appended_record_with_a_forged_link(store):
    with raw(store) as db:
        db.execute("INSERT INTO audit VALUES(NULL,'t',0,?,'chrome.restore_tabs','true','false',3,zeroblob(32))",(TARGET,))
    assert 'WSET-AUDIT-CHAIN: sequence 4 does not match its hash' in store.verify()['problems']


def test_verify_detects_projection_drift(store):
    with raw(store) as db:
        db.execute("UPDATE stored_values SET value_json='false'")
    report=store.verify()
    assert not report['ok'] and report['problems']==[f'WSET-AUDIT-REPLAY: value {TARGET} chrome.restore_tabs differs from its history']
    with raw(store) as db:
        db.execute("INSERT INTO stored_values VALUES(?,?,?,1)",('urn:willset:system:other','chrome.restore_tabs','true'))
        db.execute("UPDATE stored_values SET value_json='true' WHERE target=?",(TARGET,))
    assert store.verify()['problems']==['WSET-AUDIT-REPLAY: value urn:willset:system:other chrome.restore_tabs differs from its history']


def test_verify_detects_changed_definition(store):
    with raw(store) as db:
        db.execute("UPDATE definitions SET description='changed'")
    assert store.verify()['problems']==['WSET-AUDIT-REPLAY: definition chrome.restore_tabs differs from its audit record']


def schema_1_database(path):
    """Write a database exactly as willset schema 1 (before the audit chain) left it."""
    os.close(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
    db=sqlite3.connect(path,isolation_level=None)
    for name,arity in (('require_admin',0),('validate_target',1),('validate_value',2)):
        db.create_function(name,arity,lambda *_:1)
    db.create_function('actor_uid',0,os.geteuid)
    db.executescript((Path(__file__).parents[1]/'willset/schema.sql').read_text())
    db.execute('INSERT INTO definitions VALUES(?,?,?,?)',('chrome.restore_tabs','boolean','true',''))
    db.execute("INSERT INTO audit VALUES(NULL,'2026-10-07T00:00:00.000Z',?,'urn:willset:registry:definitions','chrome.restore_tabs',NULL,?,0)",
               (os.geteuid(),'{"type":"boolean","default":true,"description":""}'))
    db.execute('INSERT INTO settings(target,key,value_json,expected_revision) VALUES(?,?,?,0)',(TARGET,'chrome.restore_tabs','false'))
    db.close()


def test_schema_1_database_is_migrated_with_its_history(tmp_path):
    path=tmp_path/'settings.sqlite'
    schema_1_database(path)
    readonly=Store(path,readonly=True)
    assert readonly.connection.execute('PRAGMA user_version').fetchone()[0]==1
    assert not readonly.verify()['ok'] and 'migrate' in readonly.verify()['problems'][0]
    readonly.close()
    migrated=Store(path)
    assert migrated.connection.execute('PRAGMA user_version').fetchone()[0]==2
    assert migrated.verify()['ok'] and migrated.verify()['records']==2
    migrated.set(TARGET,'chrome.restore_tabs',True,1)
    assert migrated.verify()['ok'] and migrated.verify()['records']==3
    migrated.close()


def test_sql_writes_and_interleaved_writers_extend_one_chain(store):
    other=Store(store.path)
    try:
        store.sql('UPDATE settings SET value_json=?,expected_revision=2 WHERE target=?',('false',TARGET),write=True)
        other.define('chrome.homepage','string','about:blank')
        other.set(TARGET,'chrome.homepage','https://example.org',0)
        store.set(TARGET,'chrome.restore_tabs',True,3)
        report=other.verify()
        assert report['ok'] and report['records']==7
        assert report['head']==store.verify()['head']
    finally:
        other.close()


def test_cli_verify_succeeds_on_a_clean_database(store,capsys):
    assert main(['--db',str(store.path),'verify'])==0
    assert json.loads(capsys.readouterr().out)['records']==3
