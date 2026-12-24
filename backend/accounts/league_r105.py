"""Owner-approved university season snapshots over authoritative challenge results.
No scheduling of prizes or payment actions. Student reads only bounded published
projections; the owner publication verifies every included result at write time.
"""
from datetime import timedelta
from uuid import uuid4
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,University
from cwic.finance055k import source_evidence
from .business_m09 import owner
from . import campaigns_r64 as svc, group_d_r70 as d
from . import league_rules_r105 as rules
from .championship_rules_r101 import digest
from .campaign_rules_r64 import text

KIND='league_season'; PUBLIC='league_publication'; ROUND='league_round'


def _single(kind,identity):
    rows=list(DomainEvent.objects.filter(kind=svc.PREFIX+kind,payload__identity=identity).order_by('-pk')[:2])
    if kind==KIND and len(rows)>1:raise ValueError('Conflicting immutable season')
    return rows[0] if rows else None


def season(identity):
    row=_single(KIND,identity)
    if not row:raise ValueError('Unknown university season')
    p=row.payload
    if digest(p['policy'])!=p['policy_digest']:raise ValueError('Season policy integrity conflict')
    return row


def round_scope(cid):
    rows=list(d.events(ROUND,cid).order_by('pk')[:5])
    if len(rows)>4:raise ValueError('Conflicting league round registrations')
    scope=None;periods=set()
    for row in rows:
        p=row.payload;s=season(p['season']);policy=s.payload['policy']
        if p['season_revision']!=s.pk or p['policy_digest']!=s.payload['policy_digest'] or cid not in policy['rounds'] or p['period']!=policy['period'] or p['period'] in periods:
            raise ValueError('Conflicting league round binding')
        current=set(policy['universities'])
        if scope is not None and current!=scope:raise ValueError('Conflicting league university scope')
        scope=current;periods.add(p['period'])
    return scope,periods


@transaction.atomic
def create(actor, title,period,starts_at,ends_at,rounds,universities,evidence):
    owner(actor);svc.lock();source_evidence(evidence)
    if not starts_at or not ends_at or timezone.is_naive(starts_at) or timezone.is_naive(ends_at) or starts_at<=timezone.now() or ends_at<=starts_at or ends_at-starts_at>timedelta(days=370):raise ValueError('Future bounded season required')
    p=rules.policy(title,period,rounds,universities)
    if period=='weekly' and ends_at-starts_at>timedelta(days=7) or period=='monthly' and ends_at-starts_at>timedelta(days=31) or period=='semester' and ends_at-starts_at>timedelta(days=190):raise ValueError('Season duration exceeds period')
    names={str(u.pk):u.name for u in University.objects.filter(pk__in=p['universities'])}
    if len(names)!=len(p['universities']):raise ValueError('Unknown university')
    bindings=[]
    for cid in p['rounds']:
        c=d.campaign(cid);config=d.configured(cid)
        start=parse_datetime(c.payload['starts_at']);end=parse_datetime(c.payload['ends_at'])
        if c.payload['state']!='approved' or c.payload.get('university') or config.payload['mode']!='university' or not starts_at<=start<end<=ends_at or d.events('entrant',cid).exists():raise ValueError('Only approved global university rounds within the season, before enrollment')
        scope,periods=round_scope(cid)
        if period in periods or (scope is not None and scope!=set(p['universities'])):raise ValueError('Round already bound to a conflicting league scope or period')
        bindings.append({'campaign':cid,'configuration':config.pk,'binding':d.binding(c)})
    policy={**p,'starts_at':starts_at.isoformat(),'ends_at':ends_at.isoformat(),'names':names,'bindings':bindings}
    identity=uuid4().hex;row=svc.append(KIND,identity,{'policy':policy,'policy_digest':digest(policy),'review_digest':evidence},actor)
    for cid in p['rounds']:
        svc.append(ROUND,uuid4().hex,{'campaign':cid,'season':identity,'season_revision':row.pk,'policy_digest':row.payload['policy_digest'],'period':period},actor)
    return row


def _projection(row,now):
    p=row.payload['policy'];source_evidence(row.payload['review_digest'])
    snapshots=[];rounds=[];pending=0
    for bind in p['bindings']:
        cid=bind['campaign'];c=d.campaign(cid);config=d.configured(cid)
        scope,periods=round_scope(cid)
        if scope!=set(p['universities']) or p['period'] not in periods or config.pk!=bind['configuration'] or d.binding(c)!=bind['binding']:raise ValueError('League round changed after policy freeze')
        f=d.checked_final(cid)
        if not f:pending+=1;continue
        d.require_award_funding(cid,f)
        if f.created_at>now:raise ValueError('Future round result')
        # checked_final replays authoritative score and evidence, including appeal
        # and cancellation safeguards; never trusts the cached leaderboard alone.
        result=f.payload
        if not result['cancelled']:
            from .award_rules_r157 import require_league_contributors
            require_league_contributors(result)
        rounds.append({'campaign':cid,'cancelled':result['cancelled'],'maximum':config.payload['maximum'],'board':result['board']})
        snapshots.append({'campaign':cid,'final':f.pk,'digest':digest(result)})
    table=rules.table(p['names'],rounds)
    return {'season':row.payload['identity'],'title':p['title'],'period':p['period'],'starts_at':p['starts_at'],'ends_at':p['ends_at'],'planned_rounds':len(p['rounds']),'pending_rounds':pending,**table,'final':pending==0 and now>=parse_datetime(p['ends_at']),'result_bindings':snapshots,'season_revision':row.pk,'policy_digest':row.payload['policy_digest']}


@transaction.atomic
def publish(actor,identity,expected,evidence):
    owner(actor);svc.lock();source_evidence(evidence);row=season(identity)
    previous=svc.latest(PUBLIC,identity);svc.require_revision(previous,expected)
    if previous and previous.payload['projection']['final']:raise ValueError('Final season results are immutable')
    result=_projection(row,timezone.now())
    if not result['completed_rounds'] and not result['final']:raise ValueError('No reviewed completed round')
    # No provisional champion badge. No cash or other entitlement is generated.
    if not result['final']:
        for u in result['table']:u['champion']=False
    if previous and previous.payload['projection']==result:return previous
    return svc.append(PUBLIC,identity,{'projection':result,'projection_digest':digest(result),'review_digest':evidence},actor)


def public_rows(limit=10,offset=0):
    """Only safe university-level fields. No entrant IDs or answer keys.
    Each published snapshot was independently verified on owner publication;
    bound final-event and current award authority checks fail closed if history changes.
    """
    from django.db.models import OuterRef,Subquery
    rules.integer(limit,1,20);rules.integer(offset,0,500)
    q=DomainEvent.objects.filter(kind=svc.PREFIX+PUBLIC)
    latest=q.filter(payload__identity=OuterRef('payload__identity')).order_by('-pk').values('pk')[:1]
    rows=[];verified={}
    candidates=list(q.filter(pk=Subquery(latest)).order_by('-pk')[offset:offset+limit+1])
    for e in candidates[:limit]:
        try:
            p=e.payload['projection'];s=season(e.payload['identity'])
            if digest(p)!=e.payload['projection_digest'] or p['season_revision']!=s.pk or p['policy_digest']!=s.payload['policy_digest']:continue
            bindings=p['result_bindings'];ids=[x['final'] for x in bindings]
            finals=DomainEvent.objects.filter(pk__in=ids,kind=svc.PREFIX+'final_result').in_bulk()
            if len(ids)!=len(finals) or any(finals[x['final']].payload.get('campaign')!=x['campaign'] or digest(finals[x['final']].payload)!=x['digest'] for x in bindings):continue
            # Revalidate live authority once per distinct round in this bounded page.
            # Do not republish a held or reversed champion from a stale snapshot.
            from .award_rules_r157 import require_league_contributors
            rounds=[];policy=s.payload['policy']
            if len({x['campaign'] for x in bindings})!=len(bindings) or any(x['campaign'] not in policy['rounds'] for x in bindings):raise ValueError('Conflicting league round snapshot')
            for x in bindings:
                cid=x['campaign']
                if cid not in verified:
                    try:
                        f=d.awardable_final(cid)
                        if f and not f.payload['cancelled']:require_league_contributors(f.payload)
                        verified[cid]=f
                    except (KeyError,TypeError,ValueError):verified[cid]=None
                f=verified[cid]
                if not f or f.pk!=x['final'] or digest(f.payload)!=x['digest']:raise ValueError('League result no longer authorized')
                config=d.configured(cid);bind=next((b for b in policy['bindings'] if b['campaign']==cid),None)
                scope,periods=round_scope(cid)
                if not bind or scope!=set(policy['universities']) or policy['period'] not in periods or config.pk!=bind['configuration'] or d.binding(d.campaign(cid))!=bind['binding']:raise ValueError('League round binding changed')
                rounds.append({'campaign':cid,'maximum':config.payload['maximum'],'cancelled':f.payload['cancelled'],'board':f.payload['board']})
            table=rules.table(policy['names'],rounds)
            pending=len(policy['rounds'])-len(rounds)
            is_final=p['final']
            if type(is_final) is not bool or (is_final and (pending or e.created_at<parse_datetime(policy['ends_at']))):raise ValueError('Invalid final season chronology')
            if not is_final:
                for u in table['table']:u['champion']=False
            if p['pending_rounds']!=pending or p['planned_rounds']!=len(policy['rounds']) or any(p[k]!=v for k,v in table.items()) or any(p[k]!=policy[k] for k in ('title','period','starts_at','ends_at')) or p['season']!=e.payload['identity']:raise ValueError('League publication no longer matches reviewed results')
            # Explicit public fields; never return event digests, private proof, or users.
            safe={k:p[k] for k in ('season','title','period','starts_at','ends_at','planned_rounds','pending_rounds','completed_rounds','cancelled_rounds','final')}
            safe['table']=[{k:r[k] for k in ('university','label','rank','score_bp','rounds_played','round_wins','champion')} for r in p['table']]
            rows.append(safe)
        except (KeyError,TypeError,ValueError):continue
    return rows, offset+limit if len(candidates)>limit and offset+limit<=500 else None
