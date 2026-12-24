"""Strict reviewed exception input; whole or explicitly apportioned independently identified case."""
import re
from .business_rules_m09 import integer

def parse(raw):
    if not isinstance(raw,str) or len(raw)>10000:raise ValueError('Invalid netted cases')
    out=[];seen=set()
    for line in raw.splitlines():
        if not line.strip():continue
        fields=[x.strip() for x in line.split(',')]
        if len(fields) not in (4,5):raise ValueError('Expected case,route,evidence,advance allocations or dash[,deducted kobo]')
        case,route,evidence,parts=fields[:4]
        if len(fields)==5 and not re.fullmatch(r'[1-9][0-9]{0,12}',fields[4]):raise ValueError('Explicit positive deduction amount required')
        if not re.fullmatch(r'[1-9][0-9]{0,18}',case) or route not in ('subscription','m15') or not re.fullmatch(r'[a-f0-9]{64}',evidence) or int(case) in seen:raise ValueError('Invalid or duplicate netted case')
        seen.add(int(case));alloc=[]
        if route=='subscription':
            if parts!='-':raise ValueError('Subscription must not specify commercial advances')
        elif parts=='current':
            alloc=[]
        else:
            from .grouped_reversal_rules_r72 import parse as part_parse
            alloc=[list(x) for x in part_parse(parts.replace(':',',').replace(';','\n'))]
        out.append({'case':int(case),'route':route,'evidence':evidence,'parts':alloc,**({'current':True} if route=='m15' and parts=='current' else {}),**({'requested_amount':int(fields[4])} if len(fields)==5 else {})})
    if len(out)>50 or len({x['evidence'] for x in out})!=len(out):raise ValueError('Unique bounded evidence required')
    return sorted(out,key=lambda x:x['case'])

def review_link(kind,ident,batch,amount):
    if kind not in ('refund','dispute'):raise ValueError('Final refund or lost dispute required')
    return {'id':integer(ident,1),'kind':kind,'settlement':integer(batch,1),'amount':integer(amount,1),'reviewed':True}
