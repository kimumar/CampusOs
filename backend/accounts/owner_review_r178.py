"""Read-only handoffs into authoritative owner workflows. No model, send or payout."""
from django.utils import timezone
from cwic.models import Announcement,AcademicUnit,DomainEvent,PublishingGrant,RepresentativeGrant
from .models import SupportTicket
from .business_m09 import owner
from .campaigns_r64 import PREFIX
from .executive_action_rules_r176 import digest,timestamp

DRAFT=PREFIX+'executive_private_draft_r176'

def private_draft(actor,pk,kind):
    owner(actor)
    if type(pk) is not int or not 0<pk<2**63 or kind not in ('support_draft','competition_draft'):raise ValueError('Invalid draft reference')
    r=DomainEvent.objects.filter(pk=pk,kind=DRAFT,payload__type=kind,payload__actor=str(actor.pk)).first()
    if not r:raise ValueError('Current owner draft required')
    return r

def ticket_context(actor,ticket_id,draft_id):
    owner(actor);ticket=SupportTicket.objects.get(pk=ticket_id)
    r=private_draft(actor,draft_id,'support_draft')
    if r.payload['draft']['ticket']!=ticket.pk:raise ValueError('Wrong ticket')
    if ticket.is_resolved:raise ValueError('Ticket already resolved')
    if ticket.chat_messages.filter(source='student',created_at__gt=r.created_at).exists():raise ValueError('Student replied after draft creation; prepare a fresh draft')
    from .support_chat_r180 import review_snapshot
    target={'id':ticket.pk,'resolved':ticket.is_resolved,'message_hash':digest({'message':ticket.message,'category':ticket.category}),'thread_sha256':review_snapshot(ticket)}
    if r.payload.get('target_hash')!=digest(target):raise ValueError('Review a fresh draft against current ticket evidence')
    return {'ticket':ticket,'draft':r.payload['draft']['body'],'draft_id':r.pk}

def competition_context(actor,draft_id,campaign):
    r=private_draft(actor,draft_id,'competition_draft');d=r.payload['draft'];p=campaign.payload
    from cwic.models import University
    u=University.objects.get(pk=d['university_id'])
    if r.payload.get('target_hash')!=digest({'id':u.pk,'name':u.name,'registry_key':u.registry_key,'metadata':u.registry_metadata}):raise ValueError('Review a fresh draft against the current institution')
    if p['terms']['kind']!='challenge' or p.get('university')!=d['university_id'] or timestamp(p['starts_at'])!=timestamp(d['starts_at']) or timestamp(p['ends_at'])!=timestamp(d['ends_at']) or p['state']!='approved' or timestamp(p['starts_at'])<=timezone.now():raise ValueError('Approved future campaign does not match draft scope and schedule')
    return d

def class_history(actor,unit_id,level,*,before_id=None):
    owner(actor)
    if type(unit_id) is not int or unit_id<1 or not isinstance(level,str) or not 1<=len(level)<=40:raise ValueError('Exact class scope required')
    unit=AcademicUnit.objects.get(pk=unit_id)
    from cwic.rep_authority_r178 import reviewed_roles
    q=Announcement.objects.filter(unit_id=unit_id,university_id=unit.university_id,level=level,faculty='',course__isnull=True)
    if before_id is not None:
        if type(before_id) is not int or before_id<1:raise ValueError('Invalid cursor')
        q=q.filter(pk__lt=before_id)
    rows=list(q.order_by('-pk')[:51]);roles=reviewed_roles(unit_id,level)
    from cwic.rep_rules_r178 import eligible_grants
    eligible=set(eligible_grants(roles))
    grants=[{'id':pk,'account':str(uid),'role':role,'can_publish':pk in eligible} for pk,uid,role in roles]
    reviewed={r['id'] for r in grants}
    legacy=[{'id':g.pk,'account':str(g.user_id),'active_flag':g.active,'expires_at':g.expires_at,'type':'publishing (review required)'} for g in PublishingGrant.objects.filter(unit_id=unit_id,kind='class',level=level,active=True).exclude(pk__in=reviewed).order_by('pk')[:100]]
    legacy += [{'id':g.pk,'account':str(g.user_id),'active_flag':g.active,'expires_at':g.expires_at,'type':'legacy (review required)'} for g in RepresentativeGrant.objects.filter(unit_id=unit_id,level=level,active=True).order_by('pk')[:100]]
    return {'unit':unit,'level':level,'grants':grants,'legacy':legacy,'announcements':rows[:50],'next_cursor':rows[49].pk if len(rows)>50 else None}
