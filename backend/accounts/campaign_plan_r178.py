"""Owner prepares a private listing plan; merchant submission and funding remain independent."""
from django.utils import timezone
from django.db import transaction
from . import campaigns_r64 as svc
from .listing_service_r163 import package_current,validate_creative
from .listing_rules_r163 import LISTING_KINDS
from .campaign_rules_r64 import campaign_window
from .executive_action_rules_r176 import timestamp,validate
from .business_m09 import owner
from .university_ad_pricing_m27a import quote_for_submission
from .university_ad_config_r176 import current as current_uad
from cwic.canonical_registry_r177 import canonical

def snapshot(raw):
    args=validate('campaign_plan',raw)
    d=svc.latest('listing_draft',args['draft_id']);p=svc.latest('package',args['package_id'])
    if not d or d.payload.get('submitted') or not package_current(p) or p.payload['kind'] not in LISTING_KINDS:raise ValueError('Current private listing and package required')
    b=svc.latest('partner',d.payload['partner']);switch=svc.latest('switch',p.payload['kind'])
    if not b or b.payload['state']!='approved' or not switch or not switch.payload['enabled']:raise ValueError('Approved business and category required')
    validate_creative(d.payload['creative'])
    ids=sorted({canonical(v) for v in args['university_ids']})
    uad=args['university_ad'] or (p.payload['kind']=='event' and bool(ids))
    if (not uad and len(ids)>1) or (p.payload['kind']=='campus_business' and not ids):raise ValueError('Invalid listing targeting')
    rev=current_uad()[0];q=quote_for_submission(ids,rev) if uad else None
    start,end=campaign_window(timestamp(args['starts_at']),timestamp(args['ends_at']),q['days'] if q else p.payload['days'])
    return d.pk,{'draft_revision':d.pk,'partner_revision':b.pk,'category_revision':switch.pk,'package':p.payload['identity'],'package_revision':p.pk,'package_title':p.payload['title'],'uad_revision':rev,'university_ad':uad,'university_ids':ids,'starts_at':start,'ends_at':end,'amount_kobo':q['amount_kobo'] if q else p.payload['amount_kobo'],'owner_plan':d.payload.get('owner_plan')}

def prepare(actor,args,revision,reason):
    owner(actor);svc.lock();current,plan=snapshot(args)
    svc.require_revision(svc.latest('listing_draft',args['draft_id']),revision)
    if timestamp(plan['starts_at'])<=timezone.now():raise ValueError('Future schedule required')
    d=svc.latest('listing_draft',args['draft_id']);plan.pop('owner_plan',None)
    return svc.append('listing_draft',args['draft_id'],{**d.payload,'owner_plan':{**plan,'reason':reason}},actor)

@transaction.atomic
def submit_plan(actor,identity,expected):
    svc.student_account(actor);svc.lock();d=svc.latest('listing_draft',identity);svc.require_revision(d,expected)
    if not d or d.payload['partner']!=str(actor.pk) or d.payload.get('submitted') or not d.payload.get('owner_plan'):raise PermissionError('Current own reviewed plan required')
    plan=d.payload['owner_plan'];args={'draft_id':identity,'package_id':plan['package'],**{k:plan[k] for k in ('starts_at','ends_at','university_ids','university_ad')}}
    _,now=snapshot(args)
    for k in ('partner_revision','category_revision','package_revision','uad_revision','university_ids','university_ad','starts_at','ends_at','amount_kobo'):
        if plan[k]!=now[k]:raise ValueError('Plan changed; obtain a new reviewed proposal')
    return svc.submit(actor,plan['package'],'','',timestamp(plan['starts_at']),timestamp(plan['ends_at']),None,plan['package_revision'],draft_id=identity,draft_revision=expected,university_ids=plan['university_ids'],university_ad=plan['university_ad'],expected_uad_revision=plan['uad_revision'])
