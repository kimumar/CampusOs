"""Additive public institution seed. Never confer academic membership or grant authority."""
import json,re,unicodedata
from pathlib import Path
from collections import defaultdict

def normalize(value):
    return re.sub(r'[^a-z0-9]+','',unicodedata.normalize('NFKD',value).casefold())

def load_rows():
    return json.loads((Path(__file__).parent/'data/public_institutions_r174.json').read_text(encoding='utf8'))

def terms(row):
    return {normalize(x) for x in [row['name'],row['abbreviation'],*row['aliases'],row['key']] if x}

def reconcile(rows,existing):
    """Pure plan. Ambiguous matches abort atomically; no primary-key rewrites."""
    index=defaultdict(set)
    for item in existing:
        for value in (item['name'],item['code'],item.get('registry_key') or '',*item.get('aliases',[])):
            if value:index[normalize(value)].add(item['id'])
    seen=set();keys=set();plan=[];claimed_terms={}
    for row in rows:
        key=row['key']
        if key in keys or row['ownership'] not in ('Federal','State') or row['kind'] not in ('university','polytechnic') or not row['name'].strip():raise ValueError('Invalid public registry record')
        keys.add(key)
        for term in terms(row):
            if term in claimed_terms and claimed_terms[term]!=key:raise ValueError('Conflicting registry aliases: '+term)
            claimed_terms[term]=key
        matches=set().union(*(index[t] for t in terms(row)))
        if len(matches)>1:raise ValueError('Existing institution conflict: '+key)
        pk=next(iter(matches),None)
        if pk is not None and pk in seen:raise ValueError('Existing institution matched twice')
        if pk is not None:seen.add(pk)
        plan.append((pk,row))
    return plan
