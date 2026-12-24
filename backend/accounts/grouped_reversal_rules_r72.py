"""Exact reviewed cross-tranche allocation. No inferred allocation or duplicate source."""
import re
from .business_rules_m09 import integer

def parse(raw):
    if not isinstance(raw,str) or len(raw)>8000:raise ValueError('Invalid reversal allocation list')
    parts=[]
    for row in raw.splitlines():
        if not row.strip():continue
        fields=[x.strip() for x in row.split(',')]
        if len(fields)!=2 or any(not re.fullmatch(r'[1-9][0-9]{0,18}',x) for x in fields):raise ValueError('Expected advance ID,refund kobo')
        parts.append(tuple(map(int,fields)))
    if not 1<=len(parts)<=100 or len(set(i for i,_ in parts))!=len(parts):raise ValueError('Unique original advance allocations required')
    return sorted(parts)

def exact_parts(amount,parts,available):
    integer(amount,1)
    if not 1<=len(parts)<=100 or len(set(i for i,_ in parts))!=len(parts) or sum(n for _,n in parts)!=amount:raise ValueError('Reversal allocations must equal exact provider case amount')
    for ident,n in parts:
        integer(ident,1);integer(n,1)
        if ident not in available or n>available[ident]:raise ValueError('Reversal exceeds original advance capacity')
    return True

def clearing(lines):return [('provider_clearing' if a=='bank' else a,d,c) for a,d,c in lines]

def bank_debit(amount):
    integer(amount,1)
    return [('provider_clearing',amount,0),('bank',0,amount)]
