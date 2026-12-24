"""Release 036 bounded ingestion using existing Campus Gigs tables and owner controls."""
from .legacy_fence_r98 import fenced_atomic
from collections import Counter
from datetime import timedelta,datetime,time
from urllib.parse import urlsplit,unquote
import re,hashlib,os,time as clock
from django.db import transaction,DatabaseError
from django.db.models import Count,Q
from django.utils import timezone
from django.utils.dateparse import parse_date,parse_datetime
from .models036 import JobVerification036
from .department_matching import CAREERS
from .models import JobSource,JobOpportunity,JobCandidate,CareerCategory,MaintenanceRun
from .auto_rules import evaluate,BEGINNER_TITLE,BEGINNER_REQUIREMENTS,category_slugs,STATES
from .ai_review_import034 import classify_eligibility
from .automation035 import board_config,HOSTS,ADAPTERS,REMOTE_NEUTRAL
from .automation_control035 import settings_now,last_attempts,due,SOURCE
from .safety036 import Transport,FetchError,checked,canonical,fingerprint,pay_evidence,is_generic,link_open,RESTRICTED
from .holds043b import DETAIL_RECHECK,record_outcome
from .backlog_rules_r81 import definite_closed_error, restriction_text, explicit_nigeria_scope
from .lifecycle045 import compact_outcome, same_discard, mark_removed, DEFINITE, observation_hash
from .qualification044 import pay as intelligent_pay, evaluation_row, BEGINNER as EXTRA_BEGINNER
from .semantics047 import assess, evaluation_description, VERSION as SEMANTIC_VERSION
from .queue047 import prioritize_rows, dimensions, ordered_recovery
from .adapters036 import collect,hosts_for,normalize_feed,collect_authorized_feed
from .structured035 import Page,walk,job_url
from .strategy037 import priority
from . import licensed040 as licensed
from . import aggregators043a as agg
from .autonomy_policy042 import usable_response, valid_row_shape, explicit_access_denial
from cwic.career_ai_r139 import bounded_review_batch

FEEDS={'json','rss','xml','atom','json_cursor','csv','jsonl'}
TASK='gigs036'

def config(source):
    if source.access_method==licensed.PROVIDER:return licensed.config(source)
    if source.access_method in agg.PROVIDERS:return agg.config(source)
    if source.access_method in FEEDS:
        p=urlsplit(source.base_url);checked(source.base_url,{p.hostname} if p.hostname else set())
        if not p.path.strip('/'):raise ValueError('Exact authorized feed path required')
        return {'provider':source.access_method,'host':p.hostname,'name':source.name,'employer':source.name,'url':source.base_url}
    return board_config(source)

def screen(row,cfg,permission):
    title=row['title'];desc=row.get('_screening_description','');loc=row.get('location','');p=cfg['provider']
    url=row['application_url'];hosts=set(licensed.ATS) if p==licensed.PROVIDER else set(HOSTS.get(p,())) or {cfg.get('host')}
    try:
        parsed=checked(url,hosts)
        if not parsed.path.strip('/') or (p in HOSTS and len(parsed.path.strip('/').split('/'))<2):raise ValueError('Not an individual vacancy')
        if p in agg.PROVIDERS and not agg.valid_link(p,url):raise ValueError('Not an individual provider listing')
        if p==licensed.PROVIDER and licensed.direct_url(url)!=url:raise ValueError('Not a direct licensed vacancy')
        if p=='structured' and not job_url(url,cfg['host']):raise ValueError('Not an individual structured vacancy')
        if p in ('personio','recruitee') and not re.fullmatch(r'/job/\d+/?' if p=='personio' else r'/o/[A-Za-z0-9_-]+/?',parsed.path):raise ValueError('Not an individual employer vacancy')
        if p in FEEDS and parsed.path.strip('/').lower() in ('jobs','careers','apply','register','signup','opportunities','projects'):raise ValueError('Generic listing')
        if p in HOSTS and unquote(parsed.path).strip('/').split('/')[0].casefold()!=str(cfg['board']).casefold():raise ValueError('Wrong employer board')
    except ValueError:return 'reject','invalid_or_unapproved_link',{},'unknown'
    if is_generic(title) or re.search(r'\b(?:not an active (?:job|opening)|not a current (?:job|opening)|no current vacancies|future projects only|not currently hiring)\b',desc,re.I):return 'reject','generic_registration',{},'unknown'
    if row.get('_geography_excluded'):return 'reject','geographic_exclusion',{},'excluded'
    from cwic.opportunity_semantics056 import fee_text
    if re.search(r'\b(?:(?:application|registration|recruitment|processing|training) fee (?:is |will be )?(?:required|mandatory|payable)|pay (?:an? |the )?(?:registration|application|training|processing|recruitment) fee|upfront (?:payment|fee) required|purchase (?:a )?starter kit|send (?:money|payment) (?:to apply|before applying))\b',fee_text(desc),re.I):return 'reject','upfront_fee',{},'unknown'
    semantic=assess(row,desc)
    pay,evidence=intelligent_pay(title,desc,pay_evidence)
    if semantic['foreign_unpaid']:
        pay,evidence=('conflict','') if pay=='paid' else ('unpaid','')
    if pay=='conflict':return 'hold','compensation_conflict',{},'unknown'
    if semantic['experience_high']:return 'reject','experience_over_two_years',{},'unknown'
    if semantic['senior']:return 'reject','senior_title',{},'unknown'
    if semantic['negative_beginner']:return 'reject','beginner_explicitly_excluded',{},'unknown'
    # Commission-only/self-funded are not volunteering or guaranteed compensation.
    if pay=='unpaid' and re.search(r'\b(?:commission[- ]only|self[- ]funded)\b',title+' '+desc,re.I):return 'reject','unpaid',{},'unknown'
    # Keep explicit exclusions in the original text; translated signals cannot override them.
    status=classify_eligibility({'location':loc,'source_evidence':desc})
    if status=='excluded':return 'reject','geographic_exclusion',{},status
    evrow=evaluation_row(row,desc)
    evrow['description']=evaluation_description(evrow['description'],semantic)
    if not evrow.get('workplace_type'):
        # Exact employer arrangement fields are stronger than a generic perk.
        modes=set(m.lower() for m in re.findall(r'(?im)^\s*(?:workplace(?: type)?|work arrangement|work model|working arrangement|work location)\s*:\s*(on[- ]?site|in[- ]office|hybrid|fully remote|remote|work from home)\s*$',desc))
        if len(modes)==1:
            mode=next(iter(modes)).lower()
            evrow['workplace_type']='onsite' if mode in ('onsite','on-site','on site','in-office','in office') else 'hybrid' if mode=='hybrid' else 'remote'
        elif not modes and semantic['remote_signal'] and not semantic['nonremote_conflict']:
            evrow['workplace_type']='remote'
        elif len(modes)>1:return 'hold','work_arrangement_conflict',{},status
    if explicit_nigeria_scope(desc) and not semantic['restricted']:
        evrow['description']+='\nApplicants in Nigeria are eligible.'
        status='confirmed'
    if semantic['global_signal'] and not semantic['restricted']:
        # The phrase is an internal canonical evidence marker, never republished.
        evrow['description']+='\nWorldwide applicants welcome.'
        status='confirmed'
    decision,reason,meta=evaluate(evrow,reuse_permitted=permission)
    if decision=='reject' or status=='excluded':return 'reject',reason if status!='excluded' else 'geographic_exclusion',{},status
    if not permission or not desc:return 'hold','permission_or_description_missing',{},status
    if row.get('_structured_geography_unresolved'):return 'hold','restricted_geography_requires_review',{},'potential'
    # Release 045: pay_unconfirmed is a historical recovery reason, not a publication gate.
    # Explicit unpaid is supplementary only; commission-only and applicant fees remain disqualifying.
    if pay not in ('paid','unconfirmed','unpaid'):return 'hold','payment_status_unknown',{},status
    if not (semantic['beginner'] in ('supported','experience_not_stated') or BEGINNER_TITLE.search(title) or BEGINNER_REQUIREMENTS.search(desc) or EXTRA_BEGINNER.search(desc) or (type(row.get('_structured_experience_months')) is int and 0<=row['_structured_experience_months']<=24) or (p in agg.PROVIDERS and row.get('_beginner_label') is True)):return 'hold','beginner_evidence_missing',{},status
    if re.search(r'\b(?:doctorate|phd|master.s degree|medical licen[cs]e) (?:is )?required\b',desc,re.I):return 'reject','advanced_qualification_required',{},status
    if semantic['restricted'] and status!='confirmed':return 'hold','work_authorization_uncertain',{},status
    if RESTRICTED.search(restriction_text(desc)) and status!='confirmed':return 'hold','work_authorization_uncertain',{},status
    if decision=='eligible' and meta['arrangement'] in ('onsite','hybrid'):
        status='confirmed'
    elif decision=='eligible' and meta['arrangement']=='remote' and status=='confirmed':
        pass
    elif decision=='eligible' and meta['arrangement']=='remote' and status=='potential' and re.fullmatch(r'(?:fully )?remote\s*[-–—, ]+\s*(?:worldwide|global|africa|west africa|nigeria)',loc.strip(),re.I):
        status='confirmed'
    elif status=='potential' and reason=='remote_nigeria_eligibility_unproven' and REMOTE_NEUTRAL.fullmatch(loc.strip()) and not RESTRICTED.search(restriction_text(desc)) and (evrow.get('workplace_type','').lower() in ('remote','fully remote') or re.search(r'\bremote\b',loc,re.I) or re.search(r'\b(?:fully remote role|this (?:role|position|job) is (?:fully )?remote)\b',desc,re.I)):
        meta={'arrangement':'remote','state':'','categories':category_slugs(title)}
    else:return 'hold',('remote_nigeria_eligibility_unproven' if reason=='evidence_sufficient' else reason),{},status
    if meta['arrangement']=='remote' and semantic['nonremote_conflict']:return 'hold','work_arrangement_conflict',{},status
    if meta['arrangement']=='remote' and semantic['restricted'] and status=='confirmed':return 'hold','restricted_geography_requires_review',{},status
    if meta['arrangement']=='remote' and status=='confirmed' and RESTRICTED.search(restriction_text(desc)):return 'hold','restricted_geography_requires_review',{},status
    if pay=='unpaid':
        if meta['arrangement']!='remote':return 'reject','unpaid_nonremote',{},status
        if status!='confirmed':return 'hold','unpaid_nigeria_unconfirmed',{},status
    end=None
    if row.get('deadline'):
        try:
            end=parse_datetime(row['deadline'])
            if end is None:
                from datetime import timezone as utc_timezone
                end=datetime.combine(parse_date(row['deadline']),time.min,tzinfo=utc_timezone.utc)-timedelta(hours=14)
            elif timezone.is_naive(end):return 'hold','invalid_deadline',{},status
        except (TypeError,ValueError):return 'hold','invalid_deadline',{},status
        if end<=timezone.now():return 'reject','expired_deadline',{},status
    meta['categories']=set(meta['categories'])
    for pattern,slugs in [(r'\b(?:ai (?:trainer|evaluator)|annotator|data rater|prompt evaluator)\b',('data-support',)),(r'\b(?:customer (?:support|service)|help desk|technical support)\b',('it-support','operations')),(r'\b(?:virtual assistant|administrative assistant|office assistant)\b',('operations',)),(r'\b(?:social media|ppc|digital marketing|lead generation|sales representative)\b',('marketing',)),(r'\b(?:bookkeeper|accountant|accounts assistant)\b',('accounting','finance'))]:
        if re.search(pattern,title,re.I):meta['categories'].update(slugs)
    if len(meta['categories'])>1:meta['categories'].discard('general')
    meta['experience_not_stated_r82']=semantic['beginner']=='experience_not_stated'
    meta.update(pay=evidence if pay=='paid' else 'Unpaid' if pay=='unpaid' else 'Compensation not disclosed', paid_confirmed=pay=='paid', deadline=end)
    return 'publish','evidence_sufficient',meta,status

def validated_recovery_screen_r139(row,cfg,quote):
    from cwic.career_ai_rules_r139 import augment
    desc=row.get('_screening_description','')
    combined=augment(desc,quote)
    # Preserve original full text and run the same independent screen. A second
    # all-whitespace view detects barriers split across source lines.
    result=screen({**row,'_screening_description':combined},cfg,True)
    if result[0]!='publish':return result
    flat=screen({**row,'_screening_description':' '.join(combined.split())},cfg,True)
    if flat[0]!='publish' or flat[3]!=result[3]:return 'hold','beginner_evidence_missing',{},'unknown'
    return result


def career_source_revision_r139(source,row,cfg):
    from .models import SourceEvidence037
    from .autonomous_feeds056 import configured
    from .autonomy_policy042 import owner_disabled
    from cwic.autonomous_opportunities056 import policy_for
    from cwic.autonomous_source_rules056 import in_scope
    from cwic.career_ai_rules_r139 import digest
    jid=row['source_id'];url=row['application_url']
    live=JobSource.objects.filter(pk=source.pk,enabled=True,distribution_permitted=True,terms_checked_at__isnull=False).first()
    if not live or live.base_url!=source.base_url or live.access_method!=source.access_method or live.name!=source.name or live.terms_checked_at!=source.terms_checked_at or config(live)!=cfg or settings_now()['paused']:return None
    ev=SourceEvidence037.objects.filter(source=live).first()
    if ev and (owner_disabled(ev) or (ev.permission_expires and ev.permission_expires<=timezone.now()) or not configured(live,ev,timezone.now())):return None
    if ev and (ev.details or {}).get('approval_mode')=='automatic_publisher_scope056':
        permission=policy_for(live.base_url,'recruitment')
        if not permission or not in_scope(url,permission):return None
    if JobCandidate.objects.filter(source_name=live.name,source_id=jid,review_status='rejected').exists() or JobOpportunity.objects.filter(application_url=canonical(url),reported_closed=True).exists():return None
    return digest([live.pk,live.base_url,live.access_method,live.terms_checked_at.isoformat(),ev.permission_url if ev else '',ev.permission_note if ev else '',str(ev.permission_expires) if ev else '',(ev.details or {}).get('publisher_digest','') if ev else '',SEMANTIC_VERSION,cfg])


def recover_screen_r139(source,row,cfg,original):
    """Optional worker-only exact-evidence recovery; never override rejection.
    The ordinary screen and subsequent verified-link/publication gates still run.
    """
    from cwic.career_ai_r139 import enabled,recover,may_consider
    from cwic.career_ai_rules_r139 import GIG_REASONS,augment,digest,possible_citation
    if not enabled() or original[0]!='hold' or original[1] not in GIG_REASONS:return original,None
    desc=row.get('_screening_description','');jid=row['source_id'];url=row['application_url']
    if not may_consider(desc):return original,None
    def source_state():return career_source_revision_r139(source,row,cfg)
    try:
        identity=source_state()
        if identity is None:return original,None
        quote=recover('gigs',identity,[jid,url,row.get('title',''),row.get('employer',''),row.get('location',''),row.get('workplace_type',''),row.get('deadline',''),row.get('_structured_experience_months'),row.get('_structured_geography_unresolved'),row.get('_geography_excluded'),row.get('_beginner_label')],desc,original[1],lambda:source_state()==identity)
        if quote is None:return original,None
        result=validated_recovery_screen_r139(row,cfg,quote)
        if result[0]!='publish' or source_state()!=identity:return original,None
        result[2]['career_ai_source_revision_r139']=identity
        return result,quote
    except (ValueError,TypeError,DatabaseError):return original,None


@bounded_review_batch
def refresh(source,request_budget=80,allow_potential=True,recovery_ids=None,recovery_records=None,recovery_checkpoint=None,prefetched=None,prepare_only=False):
    cfg=config(source)
    if not source.enabled or not source.terms_checked_at or not source.distribution_permitted or JobSource.objects.filter(pk=source.pk,evidence037__permission_expires__lte=timezone.now()).exists():raise ValueError('Explicit current approved indexing required')
    from .autonomous_feeds056 import configured,MODE
    from .models import SourceEvidence037
    managed=SourceEvidence037.objects.filter(source_id=source.pk).first()
    if managed and not configured(source,managed,timezone.now()):raise ValueError('Publisher permission withdrawn')
    publisher_scope=None
    if managed and (managed.details or {}).get('approval_mode')==MODE:
        from cwic.autonomous_opportunities056 import policy_for,robots_allows
        publisher_scope=policy_for(source.base_url,'recruitment')
        if not publisher_scope or not robots_allows(source.base_url):raise ValueError('Publisher access denied')
    provider=cfg['provider']
    if prepare_only:
        from .parallel046 import PARALLEL_PROVIDERS
        if provider not in PARALLEL_PROVIDERS :raise ValueError('Only supported ATS refreshes can be prepared in a child')
    t=Transport({licensed.HOST} if provider==licensed.PROVIDER else hosts_for(cfg),budget=request_budget,delay=2.1 if provider==licensed.PROVIDER else .3)
    # Explicit opt-in for permission-documented public employer feed responses only.
    # Provider APIs, application links and credential-bearing requests retain existing transport.
    if provider in FEEDS and os.environ.get('CW_GIGS_PUBLIC_FEED_CACHE','0')=='1':
        from cwic.source_cache_rules056 import scope_key
        from .models import SourceEvidence037
        ev=SourceEvidence037.objects.filter(source_id=source.pk,permission_expires__gt=timezone.now()).exclude(permission_url='').exclude(permission_note='').first()
        if ev and not urlsplit(cfg['url']).query:
            scope=scope_key('recruitment',str(source.pk),[cfg,source.terms_checked_at.isoformat(),ev.permission_url,ev.permission_note,ev.permission_expires.isoformat()])
            t.public_cache=(cfg['url'],scope,provider)
    if prefetched is not None:
        original_cfg,result,used=prefetched
        if original_cfg!=cfg or not 0<=used<=request_budget:raise ValueError("Invalid prefetch checkpoint")
        t.requests=used
    elif provider==licensed.PROVIDER:
        try:result=licensed.collect(cfg,t)
        except licensed.PermissionMissing:
            from .models import SourceEvidence037
            with fenced_atomic():
                JobSource.objects.filter(pk=source.pk).update(enabled=False,distribution_permitted=False)
                SourceEvidence037.objects.filter(source_id=source.pk).update(status='review_required',last_error='Licence notice no longer present',last_probe=timezone.now())
            raise
    elif provider in agg.PROVIDERS:
        from .models import SourceEvidence037
        ev=SourceEvidence037.objects.filter(source=source).first()
        checkpoint=(ev.details or {}).get('aggregator_checkpoint043a',{}) if ev else {}
        if recovery_ids is not None and provider=='himalayas' and recovery_records:
            recovered=[];errors=[];closed_ids=[]
            for jid,url in recovery_records.items():
                if t.requests>=t.budget:break
                try:
                    row=agg.detail_himalayas(t,url)
                    if row and row['source_id']==jid and row['application_url']==url:
                        row['_provider_checked']=True;recovered.append(row)
                except FetchError as exc:
                    if explicit_access_denial(exc):raise
                    if definite_closed_error(exc) and agg.valid_link('himalayas',url):closed_ids.append(jid)
                    else:errors.append(type(exc).__name__)
            result={'candidates':recovered,'errors':[],'partial':False,'raw_count':len(recovered),'detail_errors':len(errors),'recovery_closed_ids_r81':closed_ids}
        else:
            result=agg.fetch_batch(cfg,t,recovery_checkpoint if recovery_ids is not None else checkpoint,first=None if recovery_ids is not None else agg.PROBE_CACHE.pop(provider,None))
    elif provider in FEEDS:
        result=collect_authorized_feed({**cfg,'employer':publisher_scope['publisher']} if publisher_scope else cfg,t)
    else:result=collect(cfg,t)
    if not usable_response(result):raise RuntimeError('Provider failure or no usable feed')
    partial=bool(result.get('partial') or result.get('errors'))
    now=timezone.now();counts=Counter(published=0);counts['raw']=result.get('raw_count',len(result['candidates']));counts['partial_sources']=int(partial);seen=set();ready=[]
    hosts=set(licensed.ATS) if provider==licensed.PROVIDER else set(HOSTS.get(provider,())) or {cfg.get('host')}
    links=Transport(hosts,budget=request_budget)
    rows=[row for row in result['candidates'] if valid_row_shape(row)]
    if publisher_scope:
        from cwic.autonomous_source_rules056 import in_scope
        rows=[row for row in rows if in_scope(row['application_url'],publisher_scope)]
    counts['malformed_vacancy_rows']=len(result['candidates'])-len(rows)
    counts['unique_source_candidates']=len({r['source_id'] for r in rows})
    # Oldest verification first; defer remaining link checks, not invalidate on budget exhaustion.
    times=dict(JobOpportunity.objects.filter(source=source).values_list('external_job_id','last_verified'))
    rows=sorted(rows,key=lambda x:(times.get(x['source_id']) or now-timedelta(days=36500),x['source_id']))
    from .models import SourceEvidence037
    from .expansion043 import rotate_after
    ev=SourceEvidence037.objects.filter(source=source).first()
    cursor=(ev.details or {}).get('vacancy_cursor043') if ev else None
    rows=rotate_after(rows,cursor)
    # Spend some of each source's existing link budget on its recoverable inventory.
    # Preserve the normal cursor order for the rest; no new network requests here.
    if recovery_ids is None:
        from .holds043b import stored_reason
        pending={c.source_id:stored_reason(c.description) for c in JobCandidate.objects.filter(source_name=source.name,review_status='pending').only('source_id','description')}
        rows=prioritize_rows(rows,pending,request_budget)
    if recovery_ids is not None:
        rows=ordered_recovery(rows,recovery_ids)
        counts['recovery_matched']=len(rows)
        # A recovery pass is not a full source refresh; never advance its cursor.
        partial=True
    partner_status={};partner_closed=[];partner_checked=[];partner_uncertain=[];partner_recheck_cursor=None
    if provider in agg.PROVIDERS:
        # The publisher's API is the allowed verification endpoint, not its protected HTML pages.
        # Rotate active records separately from new feed pagination; a missing feed row is not closure.
        old_rows=JobOpportunity.objects.filter(source=source,active=True,reported_closed=False).order_by('pk')
        old_cursor=(ev.details or {}).get('partner_status_cursor043a',0) if ev else 0
        old_limit=15 if provider=='himalayas' else 80
        old=[] if recovery_ids is not None else list(old_rows.filter(pk__gt=old_cursor)[:old_limit]);old+=[] if recovery_ids is not None else list(old_rows.filter(pk__lte=old_cursor)[:max(0,old_limit-len(old))])
        if old:partner_recheck_cursor=old[-1].pk
        if provider=='jobicy':
            ids=list(dict.fromkeys([r['source_id'] for r in rows]+[r.external_job_id for r in old]+list(recovery_ids or [])))
            for i in range(0,len(ids),40):
                if links.requests>=links.budget:break
                partner_status.update(agg.status_jobicy(links,ids[i:i+40]))
            for job in old:
                status_check=partner_status.get(job.external_job_id)
                if status_check=='closed':partner_closed.append(job.pk)
                elif status_check=='active':partner_checked.append(job.pk)
                elif status_check=='unknown':partner_uncertain.append(job.pk);counts['partner_status_uncertain']+=1
        else:
            fresh={r['source_id'] for r in rows}
            for job in old:
                if job.external_job_id in fresh:continue
                if links.requests>=max(0,links.budget-40):break
                try:
                    current=agg.detail_himalayas(links,job.application_url)
                    if current and current['source_id']==job.external_job_id and current['application_url']==job.application_url:
                        current['_provider_checked']=True;rows.append(current)
                    else:partner_uncertain.append(job.pk);counts['partner_status_uncertain']+=1
                except FetchError as exc:
                    if str(exc) in ('HTTP 404','HTTP 410'):partner_closed.append(job.pk)
                    elif explicit_access_denial(exc):raise
                    else:counts['partner_status_error']+=1

    # A held listing may have disappeared from the current discovery page. A
    # missing row is never closure. Only the approved provider's exact status
    # endpoint or its exact listing-detail 404/410 may resolve the old hold.
    if recovery_ids is not None and provider in agg.PROVIDERS:
        closed_ids=set(result.get('recovery_closed_ids_r81',[])) if provider=='himalayas' else {jid for jid,state in partner_status.items() if state=='closed'}
        closed_ids.intersection_update(recovery_ids)
        closed_ids.difference_update(r['source_id'] for r in rows)
        for candidate in JobCandidate.objects.filter(source_name=source.name,source_id__in=closed_ids,review_status='pending').only('source_id','title','employer','location','application_url'):
            if not agg.valid_link(provider,candidate.application_url):continue
            if provider=='himalayas' and candidate.application_url!=(recovery_records or {}).get(candidate.source_id):continue
            row={'source_id':candidate.source_id,'title':candidate.title,'employer':candidate.employer,'location':candidate.location,'application_url':candidate.application_url,'_screening_description':''}
            ready.append((row,'reject','provider_listing_unavailable',{},'unknown'))
            counts['historical_provider_closed_r81']+=1
    from .parallel046 import PARALLEL_PROVIDERS
    from .throughput046 import fresh_observation
    # Cache identical recent, independently verified ATS rows for at most six hours.
    # This never updates verification dates and never applies to licensed/partner feeds or recovery.
    fresh={}
    if provider in PARALLEL_PROVIDERS and recovery_ids is None:
        fresh={x['external_job_id']:x for x in JobOpportunity.objects.filter(source=source,active=True,reported_closed=False,last_verified__gte=now-timedelta(hours=6)).values('external_job_id','active','reported_closed','deadline','last_verified','nigeria_eligibility_status','verification036__evidence','verification036__observed_at')}
    observation={}
    recent_discards={c.source_id:c for c in JobCandidate.objects.filter(source_name=source.name,review_status='discarded045',discovered_at__gte=now-timedelta(days=7))}
    processed_cursor=cursor
    budget_blocked=False
    for row in rows:
        if recovery_ids is not None and (links.requests>=links.budget or settings_now()['paused']):break
        jid=row['source_id'];url=row['application_url']
        if same_discard(recent_discards.get(jid),row,now):
            counts['unchanged_discard_skipped']+=1
            if not budget_blocked and not row.get('_priority_recovery047'):processed_cursor=jid
            continue
        # Reject unsafe URL before any detail fetch or canonicalization.
        try: checked(url, hosts)
        except (ValueError, TypeError):
            counts['reject']+=1;counts['invalid_or_unapproved_link']+=1;continue
        if jid in seen:counts['duplicate']+=1;continue
        seen.add(jid)
        page_data=None
        previous_cursor=processed_cursor
        if not budget_blocked and not row.get('_priority_recovery047'): processed_cursor=jid
        if provider in PARALLEL_PROVIDERS and recovery_ids is None:
            observed_hash=observation_hash(row)
            observation[jid]=observed_hash
            if (fresh.get(jid,{}).get('verification036__evidence') or {}).get('assessment047',{}).get('version')==SEMANTIC_VERSION and fresh_observation(fresh.get(jid),observed_hash,now,allow_potential):
                counts['fresh_unchanged_skipped']+=1;continue
        if provider==licensed.PROVIDER:
            # The syndicator's metadata is not treated as employer evidence. The original
            # public JobPosting must confirm title, employer, geography and paid status.
            if links.requests>=links.budget:counts['deferred_budget']+=1;budget_blocked=True;processed_cursor=previous_cursor;continue
            cursor=jid
            try:
                page_data=links.public_page(url)
                if not link_open(page_data):
                    ready.append((row,'reject','closed_application',{},'unknown'));continue
                actual=licensed.primary_record(row,page_data)
                if not actual:
                    counts['primary_evidence_missing']+=1
                    continue
                row=actual
            except Exception as exc:
                if str(exc) in ('HTTP 404','HTTP 410'):
                    ready.append((row,'reject','closed_application',{},'unknown'))
                else:counts['link_unverified']+=1
                continue
        # Some provider listing endpoints omit descriptions. Read permitted structured
        # detail data only for likely beginner openings, never hidden APIs.
        if provider not in agg.PROVIDERS and not row.get('_screening_description') and links.requests<links.budget:
            try:
                page_data=links.public_page(url);page=Page();page.feed(page_data.decode('utf-8','replace'))
                from .expansion043 import enrich_verified_page
                enriched=enrich_verified_page(row,list(walk(page.objects)),page_data)
                if enriched is not None:row=enriched
            except Exception as exc:
                if explicit_access_denial(exc):raise
                if definite_closed_error(exc):
                    ready.append((row,'reject','closed_application',{},'unknown'));continue
        decision,reason,meta,status=screen(row,cfg,True)
        if provider not in agg.PROVIDERS and decision=='hold' and reason in DETAIL_RECHECK:
            from .expansion043 import enrich_verified_page
            if page_data is None and links.requests>=links.budget:
                counts['deferred_budget']+=1;budget_blocked=True;processed_cursor=previous_cursor;continue
            try:
                if page_data is None:page_data=links.public_page(url)
                page=Page();page.feed(page_data.decode('utf-8','replace'))
                enriched=enrich_verified_page(row,list(walk(page.objects)),page_data)
                if enriched is not None:
                    counts['detail_evidence_rechecks']+=1
                    row=enriched;decision,reason,meta,status=screen(row,cfg,True)
                    if decision=='publish':counts['hold_evidence_recovered']+=1
            except Exception as exc:
                if explicit_access_denial(exc):raise
                if definite_closed_error(exc):
                    ready.append((row,'reject','closed_application',{},'unknown'));continue
                counts['detail_evidence_unavailable']+=1
        recovery_quote=None;recovery_revision=None;recovery_desc=row.get('_screening_description','')
        if decision=='hold' and (provider!='jobicy' or partner_status.get(jid)=='active'):
            (decision,reason,meta,status),recovery_quote=recover_screen_r139(source,row,cfg,(decision,reason,meta,status))
            if recovery_quote:recovery_revision=meta.get('career_ai_source_revision_r139')
        if decision=='publish' and status=='potential' and not allow_potential:decision,reason='hold','owner_potential_disabled'
        if provider=='jobicy' and partner_status.get(jid)=='closed':
            decision,reason='reject','provider_listing_unavailable'
        if decision=='publish' and provider in agg.PROVIDERS:
            if provider=='jobicy':
                if partner_status.get(jid)!='active':counts['link_unverified']+=1;budget_blocked=True;continue
            elif not row.get('_provider_checked'):
                if links.requests>=links.budget:counts['deferred_budget']+=1;budget_blocked=True;processed_cursor=previous_cursor;continue
                try:
                    current=agg.detail_himalayas(links,url)
                    if not current or current['source_id']!=jid or current['application_url']!=url:
                        decision,reason='reject','provider_listing_changed'
                    else:
                        row=current;decision,reason,meta,status=screen(row,cfg,True)
                        if recovery_quote and row.get('_screening_description','')==recovery_desc and decision=='hold':
                            from cwic.career_ai_rules_r139 import augment,GIG_REASONS
                            if reason in GIG_REASONS:decision,reason,meta,status=validated_recovery_screen_r139(row,cfg,recovery_quote)
                        if decision=='publish' and status=='potential' and not allow_potential:decision,reason='hold','owner_potential_disabled'
                except FetchError as exc:
                    if str(exc) in ('HTTP 404','HTTP 410'):decision,reason='reject','closed_application'
                    elif explicit_access_denial(exc):raise
                    else:counts['link_unverified']+=1;budget_blocked=True;continue
        if decision=='publish' and provider not in agg.PROVIDERS:
            if page_data is None and links.requests>=links.budget:counts['deferred_budget']+=1;budget_blocked=True;processed_cursor=previous_cursor;continue
            try:
                # For structured public pages the existing adapter checks robots; link verification
                # uses the same approved host. ATS application URLs are explicitly approved by owner.
                if page_data is None:page_data=links.public_page(url)
                if not link_open(page_data):decision,reason='reject','closed_application'
                elif page_data:
                    # One already-required page fetch: inspect matching structured evidence even
                    # if the feed was positive. A mandatory experience or geography conflict wins.
                    from .expansion043 import enrich_verified_page
                    page=Page();page.feed(page_data.decode('utf-8','replace'))
                    enriched=enrich_verified_page(row,list(walk(page.objects)),page_data)
                    if enriched is not None:
                        row=enriched;decision,reason,meta,status=screen(row,cfg,True)
                        if recovery_quote and row.get('_screening_description','')==recovery_desc and decision=='hold':
                            from cwic.career_ai_rules_r139 import augment,GIG_REASONS
                            if reason in GIG_REASONS:decision,reason,meta,status=validated_recovery_screen_r139(row,cfg,recovery_quote)
                        if decision=='publish' and status=='potential' and not allow_potential:decision,reason='hold','owner_potential_disabled'
            except Exception as exc:
                if str(exc) in ('HTTP 404','HTTP 410'):decision,reason='reject','closed_application'
                elif explicit_access_denial(exc):raise
                else:counts['link_unverified']+=1;budget_blocked=True;processed_cursor=previous_cursor;continue
        if recovery_quote and decision=='publish' and row.get('_screening_description','')==recovery_desc:
            from cwic.career_ai_rules_r139 import digest
            meta['career_ai_citation_r139']=digest([recovery_desc,recovery_quote])
            meta['career_ai_source_revision_r139']=recovery_revision
        ready.append((row,decision,reason,meta,status))
    plan={'cfg':cfg,'provider':provider,'now':now,'counts':counts,'ready':ready,'result':result,'recovery_ids':recovery_ids,'recovery_checkpoint':recovery_checkpoint,'partner_closed':partner_closed,'partner_uncertain':partner_uncertain,'partner_checked':partner_checked,'partner_recheck_cursor':partner_recheck_cursor,'processed_cursor':processed_cursor,'budget_blocked':budget_blocked,'observation':observation,'partial':partial,'requests':t.requests+links.requests}
    if prepare_only:return plan
    return publish_prepared(source,plan)

def publish_prepared(source,plan):
    from .models import SourceEvidence037
    from .skills046d import extract_skills
    cfg=plan['cfg']
    provider=plan['provider']
    now=plan['now']
    counts=plan['counts']
    ready=plan['ready']
    result=plan['result']
    recovery_ids=plan['recovery_ids']
    recovery_checkpoint=plan['recovery_checkpoint']
    partner_closed=plan['partner_closed']
    partner_uncertain=plan['partner_uncertain']
    partner_checked=plan['partner_checked']
    partner_recheck_cursor=plan['partner_recheck_cursor']
    processed_cursor=plan['processed_cursor']
    budget_blocked=plan['budget_blocked']
    observation=plan['observation']
    partial=plan['partial']
    assessed=[]
    with fenced_atomic():
        source=JobSource.objects.select_for_update().get(pk=source.pk)
        current_policy=settings_now()
        if config(source)!=cfg or current_policy['paused']:raise ValueError('Source or owner state changed during preparation')
        if not source.enabled or not source.distribution_permitted or not source.terms_checked_at or JobSource.objects.filter(pk=source.pk,evidence037__permission_expires__lte=timezone.now()).exists():raise ValueError('Approval withdrawn during refresh')
        from .autonomous_feeds056 import configured
        current_evidence=SourceEvidence037.objects.filter(source_id=source.pk).first()
        if current_evidence and not configured(source,current_evidence,timezone.now()):raise ValueError('Publisher permission withdrawn during refresh')
        if partner_closed:counts['provider_unavailable_removed']+=mark_removed(JobOpportunity.objects.filter(source=source,pk__in=partner_closed), 'provider_listing_unavailable')
        if partner_uncertain:counts['partner_pending_recheck']+=len(partner_uncertain)
        if partner_checked:JobOpportunity.objects.filter(source=source,pk__in=partner_checked,active=True).update(last_verified=now)
        for closed in result.get('closed_urls',[]) if recovery_ids is None else []:
            counts['closed_removed']+=mark_removed(JobOpportunity.objects.filter(source=source,application_url=closed), 'closed_application')
        for row,decision,reason,meta,status in ready:
            jid=row['source_id'];url=canonical(row['application_url']);
            if decision=='publish' and meta.get('deadline') and meta['deadline']<=timezone.now():decision,reason='reject','expired_deadline'
            if decision=='publish' and status=='potential' and not current_policy.get('allow_potential',True):decision,reason='hold','owner_potential_disabled'
            if decision=='publish' and meta.get('career_ai_citation_r139'):
                if career_source_revision_r139(source,row,cfg)!=meta.get('career_ai_source_revision_r139'):
                    decision,reason,meta,status='hold','permission_or_description_missing',{},'unknown'
                else:counts['career_ai_evidence_recovered_r139']+=1
            counts[decision]+=1;counts[reason]+=1
            assessed.append(jid)
            assessment=dimensions(row,decision,reason,meta,status)
            for dimension,value in assessment['dimensions'].items():
                counts['evidence047_'+dimension+'_'+value]+=1
            prior=JobOpportunity.objects.filter(source=source,external_job_id=jid).first()
            if decision!='publish':
                if prior:
                    if decision=='reject' and reason in DEFINITE:mark_removed(JobOpportunity.objects.filter(pk=prior.pk),reason)
                    else:JobOpportunity.objects.filter(pk=prior.pk).update(active=False)
                # Store factual review metadata, not third-party descriptions.
                if len(url)<=1200 and reason!='invalid_or_unapproved_link':
                    candidate=record_outcome(JobCandidate,source.name,row,url,decision,reason,status,assessment=assessment)
                    if decision=='reject' and compact_outcome(candidate,reason,row):counts['discarded_compact']+=1
                continue
            if (prior and prior.reported_closed) or JobOpportunity.objects.filter(application_url=url,reported_closed=True).exists():
                counts['owner_or_student_flag']+=1
                record_outcome(JobCandidate,source.name,row,url,'reject','closed_application',status)
                continue
            if JobCandidate.objects.filter(source_name=source.name,source_id=jid,review_status='rejected').exists():counts['owner_rejected']+=1;continue
            urlhash=hashlib.sha256(url.encode()).hexdigest()
            if JobVerification036.objects.filter(canonical_hash=urlhash).exclude(job=prior).exists() or JobOpportunity.objects.filter(application_url=url,active=True,verification036__isnull=False).exclude(source=source,external_job_id=jid).exists():
                counts['duplicate']+=1
                candidate=record_outcome(JobCandidate,source.name,row,url,'reject','duplicate_verified',status)
                if compact_outcome(candidate,'duplicate_verified',row):counts['discarded_compact']+=1
                continue
            # Stable provider ID is authoritative; canonical link deduplicates cross-source postings.
            state=meta.get('state','');arr=meta['arrangement'];location=row.get('location','')[:160]
            job,_=JobOpportunity.objects.update_or_create(source=source,external_job_id=jid,defaults={'title':row['title'][:240],'employer':row['employer'][:200],'description':('Listing sourced from '+agg.PROVIDERS[provider]['name']+'. Availability checked using its official API; employer requirements must still be confirmed. Apply using the original provider link.' if provider in agg.PROVIDERS else '')+(' Experience not specified in published requirements; verify suitability with the employer.' if meta.get('experience_not_stated_r82') else ''),'arrangement':arr,'state':state,'city':'','nigeria_eligible':status=='confirmed','nigeria_eligibility_status':status,'paid_confirmed':meta['paid_confirmed'],'undergraduate_eligible':True,'compensation':meta['pay'][:160],'application_url':row['application_url'],'source_evidence':(licensed.CREDIT+'; ' if provider==licensed.PROVIDER else ('Source: '+agg.PROVIDERS[provider]['name']+'; provider API status checked; ' if provider in agg.PROVIDERS else ''))+('Experience not specified in published requirements; confirm suitability with employer. ' if meta.get('experience_not_stated_r82') else '')+f'Listing; location: {location}; Nigeria: {status}; pay evidence: {meta["pay"]}; {"provider status checked" if provider in agg.PROVIDERS else "application page checked"}; fingerprint: {fingerprint(row["employer"],row["title"],location)}','last_verified':now,'published_at':prior.published_at if prior and prior.published_at else now,'deadline':meta['deadline'] or (prior.deadline if prior else None),'active':True})
            JobVerification036.objects.update_or_create(job=job,defaults={'canonical_hash':urlhash,'fingerprint':fingerprint(row['employer'],row['title'],location),'observed_at':now,'evidence':{'source_id':source.pk,'location':location,'eligibility':status,'paid':meta['pay'] if meta['paid_confirmed'] else '', 'compensation_status':'paid' if meta['paid_confirmed'] else 'unpaid' if meta['pay']=='Unpaid' else 'undisclosed','application_url':row['application_url'],'http_verified':True,'assessment047':assessment,'career_ai_citation_r139':meta.get('career_ai_citation_r139',''),'skill_schema046d':1,'skills046d':extract_skills(row.get('_screening_description','')),'feed_observation046b':observation.get(jid,''),'verification_method':'provider_status_api' if provider in agg.PROVIDERS else 'application_page','arrangement':arr,'state':state}})
            JobOpportunity.objects.filter(application_url=url,active=True,verification036__isnull=True).exclude(pk=job.pk).update(active=False)
            job.categories.set([CareerCategory.objects.get_or_create(slug=s,defaults={'name':s.replace('-',' ').title()})[0] for s in meta['categories']]);counts['published']+=1;counts['published_experience' if meta['pay']=='Unpaid' else 'published_primary']+=1;counts['new_primary' if meta['pay']!='Unpaid' else 'new_experience']+=int(prior is None or not prior.active)
            counts['new_records055j' if prior is None else 'reactivated055j' if not prior.active else 'reverified055j']+=1
            JobCandidate.objects.filter(source_name=source.name,source_id=jid,review_status__in=['pending','auto_excluded','discarded045']).update(review_status='published')
        ev=SourceEvidence037.objects.select_for_update().filter(source=source).first()
        if ev and recovery_ids is None:
            ev.details={**(ev.details or {}),'vacancy_cursor043':processed_cursor}
            if provider in agg.PROVIDERS:
                ev.details['aggregator_checkpoint043a']=agg.next_checkpoint(result,(ev.details or {}).get('aggregator_checkpoint043a',{}),budget_blocked)
                if partner_recheck_cursor is not None:ev.details['partner_status_cursor043a']=partner_recheck_cursor
            ev.raw_count=counts['raw']
            fields=['details','raw_count']
            if provider==licensed.PROVIDER:
                ev.permission_expires=now+timedelta(days=30);ev.last_probe=now;fields+=['permission_expires','last_probe']
            ev.save(update_fields=fields)
        if recovery_ids is None:
            source.last_success=now;source.last_error='Partial response' if partial else '';source.save(update_fields=['last_success','last_error'])
    for key in ('new_records055j','reactivated055j','reverified055j','publish','hold','reject','published','published_primary','published_experience','duplicate','deferred_budget','link_unverified'):
        counts.setdefault(key,0)
    counts['requests']=plan['requests']
    counts['detail_errors']=result.get('detail_errors',0)
    outcome=dict(counts)
    if recovery_ids is not None:outcome['assessed_ids047']=assessed
    if recovery_ids is not None and provider in agg.PROVIDERS and 'aggregator_checkpoint' in result:
        outcome['recovery_checkpoint']=agg.next_checkpoint(result,recovery_checkpoint or {},budget_blocked)
    return outcome

def audit(*, dashboard_limit=None, now=None):
    now=now or timezone.now();alljobs=JobOpportunity.objects.all()
    from .policy import publication_catalogue
    from .legacy055k import missing_evidence
    legacy_count=alljobs.filter(active=True,paid_confirmed=True).filter(missing_evidence(now)).count()
    qs=publication_catalogue(now)
    # Count only distinct canonical URLs, not duplicate rows. Historical records remain intact.
    if dashboard_limit is not None:
        from .metrics055 import bounded_inventory, DASHBOARD_LIMIT
        if type(dashboard_limit) is not int or not 1<=dashboard_limit<=DASHBOARD_LIMIT:raise ValueError('Invalid dashboard limit')
        from django.db.models import F
        rows=qs.order_by('pk').annotate(assessment=F('verification036__evidence__assessment047'),citation=F('verification036__evidence__career_ai_citation_r139')).values('pk','application_url','nigeria_eligibility_status','source_id','arrangement','assessment','citation').distinct()[:dashboard_limit+1]
        window=bounded_inventory(rows,canonical,dashboard_limit)
        ids=window.pop('ids');statuses=window['statuses'];sources=window['sources'];arrangements=window['arrangements']
    else:
        rows=list(qs.order_by('pk').values('pk','application_url','nigeria_eligibility_status','source_id','arrangement'))
        ids=[];seen=set();statuses=Counter();sources=Counter();arrangements=Counter()
        for row in rows:
            key=canonical(row['application_url'])
            if key in seen:continue
            seen.add(key);ids.append(row['pk']);statuses[row['nigeria_eligibility_status']]+=1;sources[str(row['source_id'])]+=1;arrangements[row['arrangement']]+=1
    selected=qs.filter(pk__in=ids)
    if dashboard_limit is not None:
        # SQL aggregates on the bounded identity window, never count category joins twice.
        coverage={family:selected.filter(categories__slug__in=set(slugs)-{'general'}).aggregate(n=Count('pk',distinct=True))['n'] for family,slugs in CAREERS.items()}
    else:
        category_members={}
        for job_id,slug in selected.values_list('pk','categories__slug').iterator(chunk_size=500):
            if slug:category_members.setdefault(slug,set()).add(job_id)
        coverage={family:len(set().union(*(category_members.get(slug,set()) for slug in set(slugs)-{'general'}))) for family,slugs in CAREERS.items()}
    from .policy import eligible_jobs
    experience=eligible_jobs('',include_experience=True).filter(compensation='Unpaid',paid_confirmed=False).values_list('application_url',flat=True)
    if dashboard_limit is not None:
        exp=list(experience.order_by('pk')[:dashboard_limit+1]);unpaid_truncated=len(exp)>dashboard_limit
        unpaid_count=len({canonical(url) for url in exp[:dashboard_limit]})
    else:unpaid_count=len({canonical(url) for url in experience})
    result={'active_unpaid_remote':unpaid_count,'experience_shortfall_500':max(0,500-unpaid_count),'as_of':now.isoformat(),'active_qualifying_distinct':len(ids),'active_paid_distinct':selected.filter(paid_confirmed=True).count(),'active_compensation_undisclosed':selected.filter(paid_confirmed=False).count(),'partner_verified':selected.filter(source__access_method__in=list(agg.PROVIDERS)).count(),'partner_inventory':dict(selected.filter(source__access_method__in=list(agg.PROVIDERS)).values('source__access_method').annotate(n=Count('pk')).values_list('source__access_method','n')),'legacy_paid_unverified_by_036':legacy_count,'shortfall_1000':max(0,1000-len(ids)),'shortfall_1500':max(0,1500-len(ids)),'nigeria':dict(statuses),'arrangements':dict(arrangements),'source_contribution':dict(sources),'contributing_adapter_types':dict(selected.order_by().values('source__access_method').annotate(n=Count('pk')).values_list('source__access_method','n')),'department_family_coverage':coverage,'category_counts':list(selected.values('categories__slug').annotate(count=Count('pk',distinct=True)).order_by('-count')),'inactive_records':alljobs.filter(active=False).count(),'review_pending':JobCandidate.objects.filter(review_status='pending').count(),'registered_sources':JobSource.objects.count(),'approved_sources':JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False).count(),'operational_sources':JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False,last_success__gte=now-timedelta(days=7),last_error__in=['','Partial response']).exclude(evidence037__permission_expires__lte=now).count(),'legacy_operational_unapproved':JobSource.objects.filter(enabled=True,last_success__gte=now-timedelta(days=7),last_error='').filter(Q(distribution_permitted=False)|Q(terms_checked_at__isnull=True)).count(),'source_failures':JobSource.objects.exclude(last_error='').count()}
    if dashboard_limit is not None:
        # Count recorded verified canonical identities with SQL; URL-normalized window counts above remain separately labeled.
        window['verified_identity_count']=qs.aggregate(n=Count('verification036__canonical_hash',distinct=True))['n']
        window['unpaid_truncated']=unpaid_truncated
        result['dashboard_window']=window
        # No current publisher-coverage claim for expired permissions or future terms dates.
        permitted=JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__lte=now).exclude(evidence037__permission_expires__lte=now)
        result['approved_sources']=permitted.count()
        result['operational_sources']=permitted.filter(last_success__gte=now-timedelta(days=7),last_success__lte=now,last_error__in=['','Partial response']).count()
    return result


def ingestion_due(source, prior, now, interval, force=False):
    provider=getattr(source,'access_method','')
    if provider in agg.PROVIDERS and prior and prior.status!='failed':
        last=prior.finished_at or prior.started_at
        if last and last>now-timedelta(hours=agg.PROVIDERS[provider]['interval']):return False
    # An approved source without an ingestion attempt must not be delayed by a probe timestamp.
    # A failed attempt still obeys the existing backoff even on forced refreshes.
    if prior and prior.status == 'failed':
        return due(source, prior, now, interval, force)
    if prior is None:
        return True
    approval = source.terms_checked_at
    if approval and approval > (prior.finished_at or prior.started_at):
        return True
    return due(source, prior, now, interval, force)


def run(limit=40,force=False,request_budget=80):
    now=timezone.now();state=settings_now();before=audit();stats=Counter();started=clock.monotonic();run=MaintenanceRun.objects.create(task=TASK)
    if state['paused']:
        run.status='paused';run.finished_at=now;run.save();return {'paused':True}
    # Prioritize overdue sources before yield. Never starve new or low-yield sources.
    attempts=last_attempts();available=JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False,access_method__in=set(ADAPTERS)|FEEDS|{licensed.PROVIDER}|set(agg.PROVIDERS)).exclude(evidence037__permission_expires__lte=now)
    from .queue047 import source_rank, adaptive_limits
    from .throughput046 import source_priority
    from .owner_retry_r177 import pending,consume
    retries=pending(now)
    sources=sorted(available,key=lambda s:(s.pk not in retries,source_rank(s,attempts.get(s.pk),now,before['source_contribution'].get(str(s.pk),0))))
    cap=adaptive_limits(before['active_qualifying_distinct'],request_budget,limit)
    limit=cap['sources']
    interval=1 if before['active_qualifying_distinct']<1000 else 3 if before['active_qualifying_distinct']<max(1500,state['target']) else max(6,min(24,state['interval_hours']))
    try:
        from .parallel046 import batches,fetch_group,PARALLEL_PROVIDERS
        def parallel_host(source):
            if source.access_method not in PARALLEL_PROVIDERS:return None
            try:return next(iter(hosts_for(config(source))))
            except (ValueError,TypeError,KeyError):return None
        due_sources=[]
        for source in sources:
            if not ingestion_due(source,attempts.get(source.pk),now,interval,force):continue
            if source.access_method==licensed.PROVIDER and source.base_url not in licensed._APPROVAL_CACHE:
                from .models import SourceEvidence037
                if SourceEvidence037.objects.filter(source=source,last_probe__gt=now-timedelta(hours=1)).exists():continue
            due_sources.append(source)
        from accounts.worker_run056y import checkpoint, WorkerStop
        for group in batches(due_sources,parallel_host):
            checkpoint()
            remaining=cap['requests']-stats['requests']-stats['failed_request_reserve']
            if stats['attempted']>=limit or remaining<2 or settings_now()['paused'] or clock.monotonic()-started>cap['seconds']:break
            group=group[:min(limit-stats['attempted'],remaining//2)]
            current_ids=set(JobSource.objects.filter(pk__in=[s.pk for s in group],enabled=True,distribution_permitted=True,terms_checked_at__isnull=False).exclude(evidence037__permission_expires__lte=timezone.now()).values_list('pk',flat=True))
            group=[s for s in group if s.pk in current_ids]
            if not group:continue
            # Allocate across unprocessed due sources first; keep sufficient detail capacity.
            unprocessed=max(1,len(due_sources)-stats['attempted'])
            fair=max(12,remaining//min(100,unprocessed))
            per_source=min(cap['per_source'],fair,remaining//(2*len(group)))
            # Budget admission, cache writes and generation checks are parent-bound.
            # Process each source in turn, checking the wave's deadline between sources.
            parallel=False
            outcomes=((source,None,None,None) for source in group)
            for source,prefetched,prepared,error in outcomes:
                if settings_now()['paused'] or clock.monotonic()-started>cap['seconds']:
                    if parallel:stats['failed_request_reserve']+=2*per_source
                    stats['deferred_pause_or_time']+=1;continue
                prior=attempts.get(source.pk)
                stats['attempted']+=1;event=MaintenanceRun.objects.create(task=SOURCE,details={'source_id':source.pk});details={'source_id':source.pk};cpu_start=clock.thread_time_ns()
                try:
                    if error is not None:raise error
                    kwargs={'request_budget':per_source,'allow_potential':state.get('allow_potential',True)}
                    if prefetched is not None:kwargs['prefetched']=prefetched
                    result=publish_prepared(source,prepared) if prepared is not None else refresh(source,**kwargs);stats.update(result);details.update(result,failures=0);event.status='success'
                except WorkerStop:
                    event.status='interrupted';raise
                except Exception as exc:
                    if explicit_access_denial(exc):
                        from .models import SourceEvidence037
                        JobSource.objects.filter(pk=source.pk).update(enabled=False,distribution_permitted=False)
                        SourceEvidence037.objects.filter(source_id=source.pk).update(status='degraded',last_error=str(exc)[:160],last_probe=timezone.now())
                    stats['failed_sources']+=1;stats['failed_request_reserve']+=2*per_source;details['failures']=(prior.details.get('failures',0) if prior and prior.status=='failed' else 0)+1;details['error']=type(exc).__name__;source.last_error=type(exc).__name__;source.save(update_fields=['last_error']);event.status='failed'
                finally:
                    details['thread_cpu_ms']=max(0,(clock.thread_time_ns()-cpu_start)//1000000);stats['thread_cpu_ms']+=details['thread_cpu_ms']
                    n=details.get('new_primary',0);details['cpu_ms_per_new_qualified']=details['thread_cpu_ms']/n if n else None
                    event.finished_at=timezone.now();details['elapsed_ms']=max(0,int((event.finished_at-event.started_at).total_seconds()*1000));event.details=details;event.save(update_fields=['finished_at','details','status'])
                    consume(retries.get(source.pk),event,source)
        stats['expired']=JobOpportunity.objects.filter(active=True,deadline__lt=now).update(active=False)
        stats['stale_verified']=JobOpportunity.objects.filter(active=True,verification036__observed_at__lt=now-timedelta(days=14)).update(active=False)
        run.status='partial' if stats['failed_sources'] else 'success'
    except Exception as exc:
        from accounts.worker_run056y import WorkerStop
        run.status='interrupted' if isinstance(exc,WorkerStop) else 'failed';raise
    finally:
        after=audit();run.finished_at=timezone.now();run.details={'counters':dict(stats),'before':before,'after':after,'net_primary_growth':after['active_qualifying_distinct']-before['active_qualifying_distinct'],'net_experience_growth':after['active_unpaid_remote']-before['active_unpaid_remote'],'recovery_mode':before['active_qualifying_distinct']<1000,'eligible_sources':len(sources),'due_sources':len(due_sources) if 'due_sources' in locals() else None,'limits046':cap,'performance046':('target_achieved' if after['active_qualifying_distinct']>=1000 else 'underperforming')};run.save(update_fields=['finished_at','status','details'])
    return run.details
