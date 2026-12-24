"""Strict portable parser for independently retained deletion ledgers."""
import hashlib
import hmac
import json
import re
from uuid import UUID

MAX_LEDGER_BYTES=32*1024*1024


def parse_ledger(raw, expected_sha256=None):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_LEDGER_BYTES:
        raise ValueError('Invalid deletion ledger size')
    digest=hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and (not isinstance(expected_sha256,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',expected_sha256) or not hmac.compare_digest(digest,expected_sha256.lower())):
        raise ValueError('Deletion ledger digest mismatch')
    def unique(pairs):
        row={}
        for k,v in pairs:
            if k in row:raise ValueError('Duplicate deletion ledger key')
            row[k]=v
        return row
    row=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(row,dict) or set(row)!={'schema','accounts','restricted_accounts','unmapped_historical_events'} or type(row['schema']) is not int or row['schema']!=2 or type(row['unmapped_historical_events']) is not int or row['unmapped_historical_events']<0:
        raise ValueError('Invalid deletion ledger schema')
    def ids(key):
        values=row[key]
        if not isinstance(values,list) or any(not isinstance(v,str) for v in values):raise ValueError('Invalid account inventory')
        normalized=[str(UUID(v)) for v in values]
        if len(set(normalized))!=len(normalized):raise ValueError('Duplicate account identity')
        return set(normalized)
    erased,restricted=ids('accounts'),ids('restricted_accounts')
    if erased&restricted:raise ValueError('Conflicting account disposition')
    return erased,restricted,row['unmapped_historical_events'],digest
