"""Pure versioned aggregate operations; no academic record payloads."""
from .delta_rules_r95 import counts


def desired(item):
    if not isinstance(item,dict) or type(item.get('base_revision')) not in (str,type(None)):
        raise ValueError('Invalid delta operation')
    base=item['base_revision'] if 'base_revision' in item else False
    if base is False or isinstance(base,str) and (len(base)!=64 or any(c not in '0123456789abcdef' for c in base)):
        raise ValueError('Invalid revision')
    if item.get('operation')=='delete' and set(item)=={'date','operation','base_revision'}:
        return (True,0,0),base
    if item.get('operation')=='upsert' and set(item)=={'date','operation','base_revision','assigned','completed'}:
        return (False,*counts({'assigned':item['assigned'],'completed':item['completed']})),base
    raise ValueError('Invalid operation')


def action(current, token, target, base):
    if current == target:return 'unchanged'
    if token == base:return 'write'
    return 'conflict'
