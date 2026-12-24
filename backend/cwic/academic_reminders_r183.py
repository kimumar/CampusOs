"""Deterministic reminder schedule preview, independent of delivery adapters."""
from datetime import timedelta,datetime
from types import MappingProxyType
DEFAULTS=MappingProxyType({'class':(60,15),'exam':(1440,120),'assignment':(1440,120),'study':(30,5)})

def validate_leads(kind, values=None):
    if kind not in DEFAULTS:raise ValueError('Unknown event type')
    if values is None:return DEFAULTS[kind]
    if type(values) not in (list,tuple) or len(values)>4 or any(type(x) is not int or not 1<=x<=10080 for x in values) or len(set(values))!=len(values):raise ValueError('Invalid reminder intervals')
    return tuple(sorted(values,reverse=True))

def preview(kind,event,now,*,leads=None):
    if any(not isinstance(t,datetime) or t.utcoffset() is None for t in (event,now)):raise ValueError('Aware event clock required')
    return [{'lead_minutes':n,'at':event-timedelta(minutes=n)} for n in validate_leads(kind,leads) if event-timedelta(minutes=n)>now]
