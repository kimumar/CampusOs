"""Bounded form parsing and server-owned practice selection policy."""
import re
from datetime import datetime


def number(value, maximum=2**63-1):
    if not isinstance(value,str) or not re.fullmatch(r'0|[1-9][0-9]{0,18}',value):raise ValueError('Invalid identifier')
    n=int(value)
    if n>maximum:raise ValueError('Identifier out of range')
    return n


def selection(mode,limit):
    if mode not in ('practice','mock','sample') or type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid practice selection')
    return min(limit,3) if mode=='sample' else limit


def form_answers(form,ids,*,timed=False):
    """Only expected IDs, exactly one selection, no client time or score fields."""
    expected={str(i) for i in ids}
    controls={'csrfmiddlewaretoken','account_marker','action','token','attempt','confirm'} | ({'question'} if timed else set())
    result={}
    for key,values in form.lists():
        if len(values)!=1:raise ValueError('Repeated form field')
        if key in controls:continue
        if not key.startswith('answer_') or key[7:] not in expected:raise ValueError('Unexpected assessment field')
        if values[0]!='':result[key[7:]]=number(values[0],2**31-1 if timed else 3)
    return result


def active_deadline(start,end,now):
    if not all(isinstance(x,datetime) and x.utcoffset() is not None for x in (start,end,now)) or not start<end:raise ValueError('Invalid attempt clock')
    return start<=now<end
