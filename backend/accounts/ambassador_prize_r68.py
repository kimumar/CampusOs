"""M15 sponsor prize schedule and restricted cash using the shared journal."""
from uuid import UUID
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,BankStatementLine,BankMovement055m,JournalEntry
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import record_event,post_journal
from .commercial_collection_m15 import gate,lock
from .models import CommercialAgreementM15,StudentUser
from .business_rules_m09 import integer
from . import campaigns_r64 as svc
from .campaign_finance_r65 import evidence
from .ambassador_prize_rules_r68 import projection
SCHEDULE='finance.m15_prize_schedule_r68'
AWARD='finance.m15_prize_award_r68'
POST='finance.m15_prize_post_r68'
KINDS=(SCHEDULE,AWARD,POST)


def binding(identity):
    c=svc.latest('campaign',identity)
    if not c or not c.payload.get('agreement') or c.payload['terms']['kind']!='challenge':raise ValueError('M15 challenge required')
    a=CommercialAgreementM15.objects.get(pk=c.payload['agreement']);return c,a


def schedule(identity):return DomainEvent.objects.filter(kind=SCHEDULE,key='r68-prize-schedule:'+identity).first()


def summary(identity):
    c,a=binding(identity);s=schedule(identity)
    if not s:
        if DomainEvent.objects.filter(kind__in=(AWARD,POST),payload__campaign=identity).exists():raise ValueError('Orphan reserve activity')
        return None
    p=s.payload;source_evidence(p['evidence']);cap=integer(p['cap'],0)
    if s.created_at<a.signed_at or p['agreement']!=a.pk or p['campaign']!=identity:raise ValueError('Reserve binding conflict')
    awards={};award_rows={};last=s.created_at
    for e in DomainEvent.objects.filter(kind=AWARD,payload__campaign=identity).order_by('pk'):
        x=e.payload;source_evidence(x['evidence']);w=x['winner']
        if x['schedule']!=s.pk or w in awards or e.created_at<last:raise ValueError('Reserve award conflict')
        awards[w]=x['amount'];award_rows[w]=e
    rows=list(DomainEvent.objects.filter(kind=POST,payload__campaign=identity).order_by('pk'));events=[]
    for e in rows:
        x=e.payload;source_evidence(x['evidence']);m=BankMovement055m.objects.select_related('statement','journal').get(pk=x['movement']);op=x['operation'];n=x['amount'];w=x['winner']
        if x['schedule']!=s.pk or m.kind!='m15_prize_'+op+'_r68' or m.evidence_sha256!=x['evidence'] or m.statement_id!=x['statement'] or m.statement.signed_kobo!=(n if op=='fund' else -n) or m.statement.occurred_at<last or m.journal.reference!=e.key or m.journal.occurred_at!=m.statement.occurred_at:raise ValueError('Reserve bank identity conflict')
        if op=='pay' and (w not in award_rows or award_rows[w].created_at>m.statement.occurred_at):raise ValueError('Prize payment before approval')
        last=m.statement.occurred_at;events.append((op,n,w))
    for w,e in award_rows.items():
        funded_at_award=sum(r.payload['amount'] for r in rows if r.payload['operation']=='fund' and r.created_at<=e.created_at)
        if funded_at_award!=cap or parse_datetime(c.payload['ends_at'])>e.created_at:raise ValueError('Award precedes collected funding or challenge end')
    for e,lines in zip(rows,list(projection(cap,events,awards))):
        m=BankMovement055m.objects.get(pk=e.payload['movement'])
        if sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):raise ValueError('Reserve journal conflict')
    if set(JournalEntry.objects.filter(reference__startswith='r68-prize-post:'+identity+':').values_list('reference',flat=True))!={e.key for e in rows}:raise ValueError('Orphan reserve journal')
    totals={op:sum(n for k,n,w in events if k==op) for op in ('fund','pay','return')}
    return {'cap':cap,'funded':totals['fund'],'paid':totals['pay'],'returned':totals['return'],'awarded':sum(awards.values()),'awards':[{'winner':w,'amount':n} for w,n in awards.items()]}


@transaction.atomic
def declare(actor,identity,cap,digest,attested):
    gate(actor);lock();c,a=binding(identity);integer(cap,0)
    if attested is not True or c.payload['state']!='approved' or parse_datetime(c.payload['ends_at'])<=timezone.now():raise ValueError('Reviewed active challenge required')
    old=schedule(identity)
    if old:
        if (old.payload['cap'],old.payload['evidence'])!=(cap,digest):raise ValueError('Prize schedule immutable')
        return old
    check(actor,'Separate signed M15 prize schedule',timezone.now(),digest);evidence(digest)
    return record_event(key='r68-prize-schedule:'+identity,kind=SCHEDULE,payload={'campaign':identity,'agreement':a.pk,'cap':cap,'evidence':digest,'actor':str(actor.pk)})


@transaction.atomic
def approve(actor,identity,winner,amount,digest,attested):
    gate(actor);lock();c,a=binding(identity);s=schedule(identity);v=summary(identity);winner=str(UUID(str(winner)));integer(amount,1)
    if not s or not v or c.payload['state']!='closed' or parse_datetime(c.payload['ends_at'])>timezone.now() or attested is not True or not svc.funding(c.payload)[0]:raise ValueError('Fully funded ended challenge required')
    if not StudentUser.objects.filter(pk=winner,is_active=True,email_verified=True,is_staff=False,is_superuser=False).exists():raise ValueError('Verified winner required')
    from .group_d_r70 import authorize_award
    authorize_award(identity,winner,cash=amount)
    key='r68-prize-award:'+identity+':'+winner;old=DomainEvent.objects.filter(kind=AWARD,key=key).first()
    if old:
        if (old.payload['amount'],old.payload['evidence'])!=(amount,digest):raise ValueError('Conflicting award')
        return old
    if v['awarded']+v['returned']+amount>v['funded']:raise ValueError('Award exceeds reserve')
    check(actor,'Reviewed M15 prize result',timezone.now(),digest);evidence(digest)
    return record_event(key=key,kind=AWARD,payload={'campaign':identity,'schedule':s.pk,'winner':winner,'amount':amount,'evidence':digest,'actor':str(actor.pk)})


@transaction.atomic
def post(actor,identity,op,statement,digest,attested,winner=''):
    gate(actor);lock();c,a=binding(identity);s=schedule(identity);v=summary(identity)
    if not s or not v or attested is not True or op not in ('fund','pay','return'):raise ValueError('Reviewed prize movement required')
    line=BankStatementLine.objects.select_for_update().get(pk=statement);key='r68-prize-post:'+identity+':'+str(line.pk);winner=str(UUID(str(winner))) if winner else ''
    old=DomainEvent.objects.filter(kind=POST,key=key).first()
    if old:
        if (old.payload['operation'],old.payload['evidence'],old.payload['winner'])!=(op,digest,winner):raise ValueError('Conflicting reserve movement')
        return old
    if op=='fund' and (c.payload['state']!='approved' or parse_datetime(c.payload['ends_at'])<=timezone.now()):raise ValueError('Campaign not accepting prize funding')
    if op!='fund' and c.payload['state']!='closed':raise ValueError('Close campaign first')
    from .campaign_checkout_r66 import provider_hold
    if op=='pay' and provider_hold(identity):raise ValueError('Provider case requires review')
    n=line.signed_kobo if op=='fund' else -line.signed_kobo
    if op=='return':
        from .group_d_r70 import committed_cash,require_prize_return_ready
        require_prize_return_ready(identity)
        if max(committed_cash(identity),v['awarded'])+v['returned']+n>v['funded']:raise ValueError('Return would consume adjudicated prize commitments')
    if op=='pay':
        from .group_d_r70 import authorize_award
        authorize_award(identity,winner,cash=n)
        approval=DomainEvent.objects.filter(kind=AWARD,key='r68-prize-award:'+identity+':'+winner).first()
        if not approval or approval.payload['schedule']!=s.pk or approval.payload['amount']!=n or approval.created_at>line.occurred_at:raise ValueError('Exact independently approved award required before bank debit')
    rows=list(DomainEvent.objects.filter(kind=POST,payload__campaign=identity).order_by('pk'));events=[(e.payload['operation'],e.payload['amount'],e.payload['winner']) for e in rows]+[(op,n,winner)]
    awards={x['winner']:x['amount'] for x in v['awards']};lines=list(projection(v['cap'],events,awards))[-1]
    check(actor,line.bank_reference,line.occurred_at,digest);evidence(digest)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already matched')
    j=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed restricted M15 prize '+op,lines=lines)
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='m15_prize_'+op+'_r68',evidence_sha256=digest,reviewed_by=actor)
    e=record_event(key=key,kind=POST,payload={'campaign':identity,'schedule':s.pk,'operation':op,'amount':n,'winner':winner,'evidence':digest,'movement':m.pk,'statement':line.pk,'actor':str(actor.pk)})
    summary(identity);return e
