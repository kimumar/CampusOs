"""Own historical achievements, independent of the student's current academic unit.
Read-only, bounded, no personal roster, proof, bank data or answer transport.
"""
from . import group_d_r70 as d,campaigns_r64 as svc
from .competition_enrollment_r144 import current_user
from .competition_enrollment_rules_r144 import page
from .campaign_views_r64 import ERRORS
from cwic.models import DomainEvent


def history(user,offset=0):
    page(offset,10);u=current_user(user);uid=str(u.pk)
    entries=list(DomainEvent.objects.filter(kind=svc.PREFIX+'entrant',payload__entrant=uid).order_by('-pk')[offset:offset+11]);rows=[]
    for e in entries[:10]:
        try:
            cid=e.payload['campaign'];c=d.campaign(cid);final,held=d.display_final(cid)
            if not final and not held:continue
            row={'title':c.payload['title'],'group':e.payload['label'],'state':'held' if held else 'cancelled' if final.payload['cancelled'] else 'final','certificate':None,'cash_kobo':0}
            if final and not final.payload['cancelled']:
                row['certificate']=d.achievement(cid,e,final)
                row['cash_kobo']=d.final_allocations(final.payload).get(uid,0)
                if row['cash_kobo'] and not row['certificate']:raise ValueError('Missing own verified achievement')
            rows.append(row)
        except ERRORS:continue
    current_user(u)
    return {'rows':rows,'next_offset':offset+10 if len(entries)>10 and offset+10<=500 else None}
