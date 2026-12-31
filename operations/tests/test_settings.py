import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import time
from urllib.parse import urlencode
import pytest
from willset.store import Store, ContractError
from willset.protocol import frame, invoke, stream
from willset.nl import compile_text
from willset.willman_bridge import settings

TARGET="urn:willset:system:test"


@pytest.fixture
def store(tmp_path):
    s=Store(tmp_path/'settings.sqlite',create=True)
    s.define('chrome.restore_tabs','boolean',True)
    yield s
    s.close()


def test_defaults_revision_history_and_physical_file(store):
    assert store.get(TARGET,'chrome.restore_tabs')['revision']==0
    assert store.set(TARGET,'chrome.restore_tabs',False,0)['revision']==1
    assert store.set(TARGET,'chrome.restore_tabs',True,1)['revision']==2
    with pytest.raises(ContractError):store.set(TARGET,'chrome.restore_tabs',False,1)
    assert store.get(TARGET,'chrome.restore_tabs')['value'] is True
    audit=store.sql('SELECT * FROM audit ORDER BY sequence')
    assert [a['revision'] for a in audit]==[0,1,2]
    assert all(a['uid']==os.geteuid() for a in audit)
    assert store.path.stat().st_mode&0o777==0o600
    assert store.connection.execute('PRAGMA journal_mode').fetchone()[0]=='wal'
    assert store.connection.execute('PRAGMA synchronous').fetchone()[0]==2


@pytest.mark.parametrize('kind,value', [('boolean',1),('integer',True),('number','1'),('object',[]),('array',{}),('null',''),('secret-ref','plaintext')])
def test_invalid_definition_rolls_back(store,kind,value):
    before=store.sql('SELECT count(*) AS n FROM audit')[0]['n']
    with pytest.raises(ValueError):store.define('bad',kind,value)
    assert not store.sql("SELECT key FROM definitions WHERE key='bad'")
    assert store.sql('SELECT count(*) AS n FROM audit')[0]['n']==before


def test_sql_validation_and_cas(store):
    store.sql('INSERT INTO settings(target,key,value_json,expected_revision) VALUES(?,?,?,0)',(TARGET,'chrome.restore_tabs','false'),write=True)
    store.sql('UPDATE settings SET value_json=?,expected_revision=1 WHERE target=?',('true',TARGET),write=True)
    for payload,revision in [('false',1),('1',2),('"false"',2)]:
        with pytest.raises(sqlite3.Error):store.sql('UPDATE settings SET value_json=?,expected_revision=? WHERE target=?',(payload,revision,TARGET),write=True)
    assert store.get(TARGET,'chrome.restore_tabs')['revision']==2


@pytest.mark.parametrize('sql', ['DELETE FROM audit','UPDATE stored_values SET value_json=\'false\'','DROP TABLE audit','ATTACH DATABASE ":memory:" AS bypass','PRAGMA writable_schema=1',"SELECT load_extension('x')",'DELETE FROM settings','UPDATE definitions SET kind=\'string\''])
def test_sql_cannot_bypass_authority_audit_or_schema(store,sql):
    with pytest.raises(sqlite3.Error):store.sql(sql,write=True)


def test_read_sql_is_nonmutating(store):
    with pytest.raises(sqlite3.Error):store.sql("INSERT INTO settings(target,key,value_json,expected_revision) VALUES('urn:x:y','chrome.restore_tabs','false',0)")
    assert store.get(TARGET,'chrome.restore_tabs')['revision']==0


def test_admin_is_os_identity_not_ctx(store):
    store.uid=store.owner+10000
    response=frame(store,{'id':'spoof','proc':'willset.set','args':{'target':TARGET,'key':'chrome.restore_tabs','value':False,'expected_revision':0},'ctx':{'admin':True,'uid':0}})
    assert not response['ok']
    assert store.get(TARGET,'chrome.restore_tabs')['revision']==0
    with pytest.raises(PermissionError):store.sql("UPDATE settings SET value_json='false',expected_revision=0",write=True)


def test_transports_share_exact_engine(store):
    uri=compile_text(f'ustaw chrome.restore_tabs na false dla {TARGET} rewizja 0')
    assert invoke(store,uri)['revision']==1
    request={'id':'2','proc':'willset.get','args':{'target':TARGET,'key':'chrome.restore_tabs'}}
    output=io.StringIO();stream(store,io.StringIO(json.dumps(request)+'\n'),output)
    assert json.loads(output.getvalue())['result']['value'] is False
    assert settings('willset://settings/get?'+urlencode({'target':TARGET,'key':'chrome.restore_tabs'}),str(store.path))['revision']==1


@pytest.mark.parametrize('text',['zmień wszystko','ustaw chrome.restore_tabs na false','sudo rm -rf /','set unknown to true'])
def test_ambiguous_voice_is_not_executed(text):
    with pytest.raises(ContractError):compile_text(text)


def test_uri_duplicate_or_unknown_args_rejected(store):
    with pytest.raises(ContractError):invoke(store,'willset://settings/get?key=x&key=y&target=urn:x:y')
    response=frame(store,{'id':'bad','proc':'willset.get','args':{'admin':True}})
    assert not response['ok']


def test_two_writers_cannot_lose_update(store):
    other=Store(store.path)
    try:
        assert other.get(TARGET,'chrome.restore_tabs')['revision']==0
        store.set(TARGET,'chrome.restore_tabs',False,0)
        with pytest.raises(sqlite3.Error):other.set(TARGET,'chrome.restore_tabs',True,0)
        assert other.get(TARGET,'chrome.restore_tabs')['value'] is False
    finally:other.close()


def test_multirow_sql_rolls_back_all_values_and_audit(store):
    a,b='urn:x:a','urn:x:b'
    store.set(a,'chrome.restore_tabs',False,0)
    store.set(b,'chrome.restore_tabs',False,0)
    store.set(b,'chrome.restore_tabs',True,1)
    before=store.sql('SELECT count(*) AS n FROM audit')[0]['n']
    with pytest.raises(sqlite3.Error):store.sql("UPDATE settings SET value_json='true',expected_revision=1",write=True)
    assert store.get(a,'chrome.restore_tabs')['value'] is False
    assert store.sql('SELECT count(*) AS n FROM audit')[0]['n']==before


def test_paths_and_readonly_are_fail_closed(store,tmp_path):
    link=tmp_path/'link.sqlite';link.symlink_to(store.path)
    with pytest.raises(ContractError):Store(link)
    readonly=Store(store.path,readonly=True)
    try:
        with pytest.raises(PermissionError):readonly.set(TARGET,'chrome.restore_tabs',False,0)
    finally:readonly.close()
    with pytest.raises(FileExistsError):Store(store.path,create=True)


def test_cli_and_private_uds_worker(store,tmp_path):
    run=subprocess.run([sys.executable,'-m','willset.cli','--db',str(store.path),'get',TARGET,'chrome.restore_tabs'],capture_output=True,text=True)
    assert run.returncode==0,run.stderr
    assert json.loads(run.stdout)['value'] is True
    directory=tmp_path/'run';directory.mkdir(mode=0o700)
    sock=directory/'s.sock'
    worker=subprocess.Popen([sys.executable,'-m','willset.cli','--db',str(store.path),'serve','--socket',str(sock)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        deadline=time.monotonic()+5
        while not sock.exists() and worker.poll() is None and time.monotonic()<deadline:time.sleep(.02)
        assert sock.exists()
        assert sock.stat().st_mode&0o777==0o600
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
            client.settimeout(2);client.connect(str(sock))
            client.sendall(b'{"id":"ping","proc":"system.ping","args":{}}\n')
            assert json.loads(client.recv(4096))['result']=={'pong':True}
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
            client.connect(str(sock));client.sendall(b'\xff\n');client.shutdown(socket.SHUT_WR)
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
            client.settimeout(2);client.connect(str(sock));client.sendall(b'{"id":"after-bad-client","proc":"system.ping"}\n')
            assert json.loads(client.recv(4096))['ok']
    finally:
        worker.terminate();worker.communicate(timeout=5)
    assert not sock.exists()


def test_server_stops_when_the_signal_exception_was_lost(store,tmp_path,monkeypatch):
    import willset.protocol as protocol
    directory=tmp_path/'run';directory.mkdir(mode=0o700);sock=directory/'s.sock'
    monkeypatch.setattr(protocol,'ACCEPT_SECONDS',.01)
    stopping=[];waits=[]
    class Listener(socket.socket):
        def accept(self):
            assert self.gettimeout()==.01
            waits.append(1)
            assert len(waits)<=3,'the server ignored the stop request'
            if len(waits)==3:stopping.append(True)  # the handler ran, its exception was dropped
            return super().accept()
    monkeypatch.setattr(protocol.socket,'socket',Listener)
    with pytest.raises(KeyboardInterrupt):protocol.serve(store,sock,stopping)
    assert len(waits)==3 and not sock.exists()


def test_taskand_process_exit_contract(store):
    command=[sys.executable,'-m','willset.cli','--db',str(store.path),'task']
    uri='willset://settings/get?'+urlencode({'target':TARGET,'key':'chrome.restore_tabs'})
    success=subprocess.run(command,input=json.dumps({'uri':uri}),capture_output=True,text=True)
    assert success.returncode==0 and json.loads(success.stdout)['result']['revision']==0
    invalid=subprocess.run(command,input=json.dumps({'uri':uri,'admin':True}),capture_output=True,text=True)
    assert invalid.returncode==2 and not invalid.stdout


def test_extension_catalog_has_no_fixed_option_limit(store):
    for n in range(128):store.define(f'plugin.extra_{n}','object',{'enabled':True})
    assert len(store.sql('SELECT key FROM definitions'))==129


def test_installer_can_register_same_definition_repeatedly(store):
    first=store.sql('SELECT * FROM audit')
    store.define('chrome.restore_tabs','boolean',True)
    assert store.sql('SELECT * FROM audit')==first
    with pytest.raises(ValueError):store.define('chrome.restore_tabs','boolean',1)
    with pytest.raises(ValueError):store.define('chrome.restore_tabs','boolean',False)
    assert store.get(TARGET,'chrome.restore_tabs')['value'] is True
