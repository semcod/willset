"""Deterministic text/voice-transcript compiler; compilation grants no authority."""
import json
import re
from urllib.parse import urlencode
from .store import ContractError, encode, target_ok


def compile_text(text):
    match=re.fullmatch(r"(?:ustaw|set) ([a-z][a-z0-9_.-]*) (?:na|to) (.+) (?:dla|for) (urn:[A-Za-z0-9:._/-]+) (?:rewizja|revision) ([0-9]+)",text.strip())
    if not match:
        raise ContractError("WSET-NL: use 'ustaw KEY na JSON dla URN rewizja N'; ambiguous text is rejected")
    key,payload,target,revision=match.groups()
    value=json.loads(payload)
    target_ok(target)
    return "willset://settings/set?"+urlencode({"target":target,"key":key,"value":encode(value),"expected_revision":int(revision)})
