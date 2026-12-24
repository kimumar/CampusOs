"""Durable parsed report inventory. Financial posting stays a separate bank match."""
import hashlib,io,re,zipfile
from django.conf import settings
from django.db import transaction
from cwic.models import FinanceAttachment,DomainEvent
from cwic.services import record_event
from .google_earnings_csv_r47 import parse
from .google_itemised_settlement_r46 import _gate,_lock
from .business_m09 import owner

MAX=1048576
KIND='finance.google_earnings_staged_r47'


def unpack(raw):
    if not 0<len(raw)<=MAX:raise ValueError('Bounded report required')
    if raw.startswith(b'PK\x03\x04'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            files=z.infolist()
            if len(files)!=1 or not files[0].filename.lower().endswith('.csv') or not 0<files[0].file_size<=MAX:raise ValueError('Single bounded earnings CSV archive required')
            with z.open(files[0]) as f:raw=f.read(MAX+1)
    if not 0<len(raw)<=MAX:raise ValueError('Bounded CSV required')
    return raw


@transaction.atomic
def stage(actor,raw):
    owner(actor);_gate();_lock()
    raw=unpack(raw);orders=parse(raw);sha=hashlib.sha256(raw).hexdigest()
    FinanceAttachment.objects.get_or_create(sha256=sha,defaults={'content':raw,'content_type':'text/csv','size':len(raw),'uploaded_by':actor})
    from .models import GoogleOrderM01
    from .commerce_recovery_cases_m01 import observe
    from .google_history_inventory_r37 import KIND as INVENTORY
    old=DomainEvent.objects.filter(key='google-earnings-staged:'+sha).first()
    if old:
        if old.kind!=KIND or old.payload['orders']!=sorted(orders):raise ValueError('Report staging conflict')
        return old
    unknown=set(orders)-set(GoogleOrderM01.objects.filter(order_id__in=orders).values_list('order_id',flat=True))
    for oid in sorted(unknown):observe('google',INVENTORY,oid,reference=oid)
    return record_event(key='google-earnings-staged:'+sha,kind=KIND,payload={'evidence':sha,'orders':sorted(orders),'unknown':sorted(unknown),'money_moved':False})


def configured():
    return bool(re.fullmatch(r'pubsite_prod_rev_\d+',getattr(settings,'CW_GOOGLE_EARNINGS_BUCKET','')))


def fetch_months():
    """Read-only ADC access to Play's configured private report bucket."""
    if not configured():raise ValueError('Google earnings bucket not configured')
    _gate()
    from .models import StudentUser
    actor=StudentUser.objects.get(pk=settings.CW_GOOGLE_EARNINGS_OWNER_ID,is_active=True,is_superuser=True)
    owner(actor)
    from django.utils import timezone
    from datetime import timedelta
    from urllib.parse import quote
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    creds,_=google.auth.default(scopes=['https://www.googleapis.com/auth/devstorage.read_only'])
    today=timezone.now().date().replace(day=1);months=[]
    for _ in range(2):
        today=(today-timedelta(days=1)).replace(day=1);months.append(today.strftime('%Y%m'))
    result={'staged':0,'not_available':0,'review':0}
    with AuthorizedSession(creds) as session:
        for month in months:
            from .worker_run056y import checkpoint
            checkpoint()
            name=quote('earnings/earnings_'+month+'.zip',safe='')
            url='https://storage.googleapis.com/storage/v1/b/'+settings.CW_GOOGLE_EARNINGS_BUCKET+'/o/'+name+'?alt=media'
            with session.get(url,timeout=20,stream=True,allow_redirects=False) as response:
                if response.status_code==404:result['not_available']+=1;continue
                if response.status_code!=200:raise ValueError('Google earnings download unavailable')
                raw=bytearray()
                for chunk in response.iter_content(65536):
                    raw.extend(chunk)
                    if len(raw)>MAX:raise ValueError('Google earnings report exceeds attachment bound')
            try:stage(actor,bytes(raw));result['staged']+=1
            except (ValueError,zipfile.BadZipFile,UnicodeError):result['review']+=1
    return result
