"""Installable shell entry point; same authority checks as SQL and IPC."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import signal
import sys
from . import __version__
from .nl import compile_text
from .protocol import invoke, serve, stream
from .store import Store, encode


def main(argv=None):
    parser=argparse.ArgumentParser(prog="willset",description="Typed SQLite settings. Values are desired configuration, not host execution.")
    parser.add_argument("-V","--version",action="version",version=f"willset {__version__}")
    parser.add_argument("--db",type=Path,default=Path(os.environ.get("WILLSET_DB",str(Path.home()/'.local/share/willset/settings.sqlite'))))
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("init")
    p=sub.add_parser("define");p.add_argument("key");p.add_argument("kind");p.add_argument("default",type=json.loads);p.add_argument("--description",default="")
    p=sub.add_parser("get");p.add_argument("target");p.add_argument("key")
    p=sub.add_parser("set");p.add_argument("target");p.add_argument("key");p.add_argument("value",type=json.loads);p.add_argument("--expect",type=int,required=True)
    p=sub.add_parser("sql");p.add_argument("statement");p.add_argument("--params",type=json.loads,default=[]);p.add_argument("--write",action="store_true")
    sub.add_parser("list");sub.add_parser("history")
    sub.add_parser("verify",help="Check the audit hash chain and replay history against stored values; exit 1 on failure")
    p=sub.add_parser("invoke");p.add_argument("uri")
    p=sub.add_parser("compile");p.add_argument("text")
    sub.add_parser("worker")
    sub.add_parser("task",help="One JSON stdin/stdout invocation for a Taskand runner")
    p=sub.add_parser("serve");p.add_argument("--socket",required=True,type=Path)
    args=parser.parse_args(argv)
    store=None
    try:
        if args.command=="compile":
            print(compile_text(args.text));return 0
        readonly=args.command in {"get","list","history","verify"} or (args.command=="sql" and not args.write)
        store=Store(args.db,create=args.command=="init",readonly=readonly)
        if args.command=="init":result={"initialized":str(args.db)}
        elif args.command=="define":result=store.define(args.key,args.kind,args.default,args.description)
        elif args.command=="get":result=store.get(args.target,args.key)
        elif args.command=="set":result=store.set(args.target,args.key,args.value,args.expect)
        elif args.command=="sql":result=store.sql(args.statement,args.params,write=args.write)
        elif args.command=="list":result=store.sql("SELECT * FROM definitions ORDER BY key")
        elif args.command=="history":result=store.sql("SELECT * FROM audit ORDER BY sequence")
        elif args.command=="verify":
            result=store.verify();print(encode(result));return 0 if result["ok"] else 1
        elif args.command=="invoke":result=invoke(store,args.uri)
        elif args.command=="task":
            raw=sys.stdin.read(65537)
            if len(raw)>65536:raise ValueError("WSET-SIZE: task input exceeds 64 KiB")
            request=json.loads(raw)
            if not isinstance(request,dict) or set(request)!={"uri"}:
                raise ValueError("WSET-CONTRACT: task input must contain exactly uri")
            result={"ok":True,"result":invoke(store,request['uri'])}
        elif args.command=="worker":stream(store,sys.stdin,sys.stdout);return 0
        elif args.command=="serve":
            stopping=[]
            def interrupt(*_):
                stopping.append(True)
                raise KeyboardInterrupt()
            signal.signal(signal.SIGTERM,interrupt)
            serve(store,args.socket,stopping);return 0
        print(encode(result));return 0
    except (ValueError,TypeError,KeyError,PermissionError,sqlite3.Error) as exc:
        print(encode({"ok":False,"error":str(exc)}),file=sys.stderr);return 2
    except OSError as exc:
        print(encode({"ok":False,"error":str(exc)}),file=sys.stderr);return 1
    except KeyboardInterrupt:
        return 130
    finally:
        if store is not None:store.close()


if __name__=="__main__":
    raise SystemExit(main())
