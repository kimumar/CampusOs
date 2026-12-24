from urllib.parse import urlsplit
from datetime import date
import re
from .campaign_rules_r64 import text

def validate_refresh(raw):
    if type(raw) is not dict or set(raw)!= {'rows'} or type(raw['rows']) is not list or not 1<=len(raw['rows'])<=20:raise ValueError('Review 1–20 public records per proposal')
    rows=[]
    for r in raw['rows']:
        if type(r) is not dict or set(r)!= {'key','name','abbreviation','aliases','state','ownership','kind','source','reviewed_on'}:raise ValueError('Complete registry record required')
        if type(r['key']) is not str or not re.fullmatch(r'ng-[a-z0-9-]{1,75}',r['key']):raise ValueError('Stable public key required')
        if r['ownership'] not in ('Federal','State') or r['kind'] not in ('university','polytechnic'):raise ValueError('Only public university/polytechnic scope')
        src=urlsplit(r['source']);hosts={'university':{'nuc.edu.ng','www.nuc.edu.ng'},'polytechnic':{'nbte.gov.ng','www.nbte.gov.ng','digitalnbte.nbte.gov.ng','www.digitalnbte.nbte.gov.ng'}}
        if src.scheme!='https' or src.hostname not in hosts[r['kind']] or src.username or src.password or src.port not in (None,443) or len(r['source'])>1000:raise ValueError('Official source URL required')
        date.fromisoformat(r['reviewed_on'])
        if type(r['aliases']) is not list or len(r['aliases'])>20:raise ValueError('Bounded aliases required')
        rows.append({**r,'name':text(r['name'],200),'abbreviation':text(r['abbreviation'],80),'state':text(r['state'],80),'aliases':[text(x,200) for x in r['aliases']]})
    return {'rows':rows}
