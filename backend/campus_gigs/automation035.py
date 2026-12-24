"""Official employer automation; conservative factual indexing and recoverable runs."""
import re
from time import thread_time_ns
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import JobSource,JobOpportunity,JobCandidate,CareerCategory,MaintenanceRun
from .auto_rules import evaluate, BEGINNER_TITLE, BEGINNER_REQUIREMENTS, UNPAID, PAID, category_slugs
from .ai_review_import034 import classify_eligibility
from .discovery import collector,ashby_approved034,smartrecruiters_approved034,workable_approved034
from . import feed_adapters035 as feeds, structured035 as structured
from .automation_control035 import settings_now,last_attempts,due,SOURCE

HOSTS={'greenhouse':('boards.greenhouse.io','job-boards.greenhouse.io'), 'lever':('jobs.lever.co',), 'ashby':('jobs.ashbyhq.com',), 'smartrecruiters':('jobs.smartrecruiters.com',), 'workable':('apply.workable.com',)}
ADAPTERS={'greenhouse':collector.collect,'lever':collector.collect,'ashby':ashby_approved034.collect_approved,'smartrecruiters':smartrecruiters_approved034.collect_approved,'workable':workable_approved034.collect_approved,'recruitee':feeds.collect,'personio':feeds.collect,'structured':structured.collect}

# Location labels with an ambiguous foreign region are not automatically published.
REMOTE_NEUTRAL=re.compile(r'^(?:\s*(?:fully\s+)?remote\s*(?:[-–—,()/ ]*\s*)?)*(?:worldwide|global|anywhere|africa|west africa|nigeria)?\s*$',re.I)
GENERIC=re.compile(r'\b(?:talent pool|talent community|join our network|expression of interest|general application|future opportunities|register your interest|open application)\b',re.I)


def board_config(source):
    provider=source.access_method
    if provider=='structured':
        host=structured.root_config(source.base_url)
        return {'name':source.name,'employer':source.name,'provider':provider,'host':host,'approved_for_discovery':True}
    if provider in ('recruitee','personio'):
        host=feeds.root_config(provider,source.base_url)
        return {'name':source.name,'employer':source.name,'provider':provider,'host':host,'approved_for_discovery':True}
    p=urlsplit(source.base_url)
    if provider not in HOSTS or p.scheme!='https' or p.hostname not in HOSTS[provider] or p.username or p.password or p.port or p.query or p.fragment:
        raise ValueError('Unsupported official board URL')
    token=p.path.strip('/')
    if not re.fullmatch(r'[A-Za-z0-9_-]{2,80}',token):raise ValueError('Board URL must contain only company identifier')
    return {'name':source.name,'employer':source.name,'provider':provider,'board':token,'company':token,'approved_for_discovery':True}

def canonical(url):
    p=urlsplit(url)
    return urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),urlencode(sorted((k,v) for k,v in parse_qsl(p.query) if not k.lower().startswith('utm_') and k.lower() not in {'ref','source'})),''))

def screen(item,provider,permitted,allow_potential=False,config=None):
    url=item['application_url']; p=urlsplit(url)
    host_ok=p.hostname in HOSTS.get(provider,()) if provider in HOSTS else bool(config and p.hostname==config.get('host'))
    valid_path=bool(structured.job_url(url,config.get('host'))) if provider=='structured' and config else len(p.path.strip('/').split('/'))>=2
    if p.scheme!='https' or not host_ok or p.username or p.password or p.port or not valid_path:
        return 'reject','invalid official vacancy URL',{},'unknown'
    if item.get('_geography_excluded'):return 'reject','explicit structured geography excludes Nigeria',{},'excluded'
    if GENERIC.search(item['title']):return 'reject','generic registration or talent pool',{},'unknown'
    desc=item.get('_screening_description',''); loc=item.get('location','')
    status=classify_eligibility({'source_evidence':desc,'location':loc})
    decision,reason,meta=evaluate({**item,'description':desc},reuse_permitted=permitted)
    if status=='potential' and re.fullmatch(r'(?:fully )?remote\s*[-–—, ]+\s*(?:worldwide|global|africa|nigeria|west africa)',loc.strip(),re.I):status='confirmed'
    if status=='excluded' or decision=='reject' or UNPAID.search(item['title']+' '+desc):return 'reject',reason,{},status
    if not permitted or not desc or re.search(r'\b(?:medical licen[cs]e|licensed physician|doctorate|phd|master.s degree) (?:is )?required\b',desc,re.I) or not (BEGINNER_TITLE.search(item['title']) or BEGINNER_REQUIREMENTS.search(desc)):
        return 'hold','permission, experience or full evidence missing',{},status
    # A known deadline is not ignored. Only accept ISO provider dates; malformed dates require review.
    deadline=item.get('deadline')
    if deadline:
        from django.utils.dateparse import parse_datetime,parse_date
        from datetime import datetime,time
        try:
            end=parse_datetime(deadline)
            if end is None:
                day=parse_date(deadline)
                if day is None:raise ValueError()
                end=datetime.combine(day,time.max)
            if timezone.is_naive(end):end=timezone.make_aware(end)
            if end<timezone.now():return 'reject','expired deadline',{},status
        except (ValueError,TypeError):return 'hold','invalid deadline',{},status
    else:end=None
    if decision=='eligible' and meta.get('arrangement')=='remote' and status=='confirmed':
        meta.update(score=95+(5 if 'flexible' in desc.lower() else 0),deadline=end)
        return 'publish',reason,meta,status
    # Preserve conservative default for review imports; enable only for automation policy.
    # Do not infer worldwide eligibility from missing geography or a foreign location label.
    remote=bool(item.get('workplace_type','').lower() in ('remote','fully remote') or re.search(r'\bremote\b',loc,re.I) or re.search(r'\b(?:fully remote role|this (?:role|position|job) is (?:fully )?remote)\b',desc,re.I))
    if allow_potential and status=='potential' and remote and item.get('workplace_type','').lower() not in ('hybrid','onsite','on-site','in-office') and not re.search(r'\b(?:this (?:role|position|job) is hybrid|on.site (?:role|position)|hybrid work schedule)\b',desc,re.I) and REMOTE_NEUTRAL.fullmatch(loc.strip()) and reason in ('remote_nigeria_eligibility_unproven','evidence_sufficient') and not re.search(r'\b(?:must (?:reside|live|be based)|only (?:applicants|candidates|residents)|work authori[sz]ation required|security clearance required)\b',desc,re.I):
        score=85+(5 if 'flexible' in desc.lower() else 0)
        return 'publish','remote; country eligibility not confirmed',{'arrangement':'remote','categories':category_slugs(item['title']),'pay_status':'paid' if PAID.search(desc) else 'unconfirmed','score':score,'deadline':end},'potential'
    return 'hold',reason,{},status

def refresh_source(source,adapter=None,allow_potential=False):
    cfg=board_config(source)
    if not source.enabled or not source.terms_checked_at:raise ValueError('Source not approved for automated collection')
    result=(adapter or ADAPTERS[source.access_method])({'sources':[cfg]})
    if result['errors']:raise RuntimeError('Provider collection failed or incomplete')
    counts={'seen':0,'published':0,'held':0,'rejected':0,'duplicates':0,'new_qualified':0}
    now=timezone.now()
    with transaction.atomic():
        source=JobSource.objects.select_for_update().get(pk=source.pk)
        if not source.enabled or not source.terms_checked_at:raise ValueError('Source disabled during collection')
        for item in result['candidates']:
            counts['seen']+=1
            decision,reason,meta,status=screen(item,source.access_method,source.distribution_permitted and bool(source.terms_checked_at),allow_potential,cfg)
            jid=item['source_id']; url=canonical(item['application_url'])
            if decision=='reject':
                JobOpportunity.objects.filter(source=source,external_job_id=jid).update(active=False)
                counts['rejected']+=1;continue
            if JobOpportunity.objects.filter(application_url=url,active=True).exclude(source=source,external_job_id=jid).exists():
                counts['duplicates']+=1;continue
            if decision=='publish':
                existing=JobOpportunity.objects.filter(source=source,external_job_id=jid).first()
                if existing and existing.reported_closed:continue
                if JobCandidate.objects.filter(source_name=source.name,source_id=jid,review_status='rejected').exists():continue
                job,created=JobOpportunity.objects.update_or_create(source=source,external_job_id=jid,defaults={'title':item['title'],'employer':item['employer'],'description':'','arrangement':'remote','nigeria_eligible':status=='confirmed','nigeria_eligibility_status':status,'paid_confirmed':meta['pay_status']=='paid','undergraduate_eligible':True,'application_url':url,'source_evidence':f'Official listing; Nigeria {status}; quality score {meta["score"]}. Verify qualifications and country acceptance on employer site.','last_verified':now,'published_at':existing.published_at if existing and existing.published_at else now,'deadline':meta['deadline'] or (existing.deadline if existing else None),'active':True})
                job.categories.set([CareerCategory.objects.get_or_create(slug=s,defaults={'name':s.replace('-',' ').title()})[0] for s in meta['categories']]);counts['published']+=1;counts['new_qualified']+=int(created)
                JobCandidate.objects.filter(source_name=source.name,source_id=jid,review_status='pending').update(review_status='published')
            else:
                # An observed but unverified listing must not keep a stronger eligibility claim.
                JobOpportunity.objects.filter(source=source,external_job_id=jid).update(active=False)
                JobCandidate.objects.get_or_create(source_name=source.name,source_id=jid,defaults={'title':item['title'],'employer':item['employer'],'location':item.get('location',''),'application_url':url,'description':f'Eligibility: {status}. Review: {reason}.'})
                counts['held']+=1
        source.last_success=now;source.last_error='';source.save(update_fields=['last_success','last_error'])
    return counts

def run_batch(limit=40,force=False):
    now=timezone.now();settings=settings_now()
    if settings['paused']:return {'paused':True}
    run=MaintenanceRun.objects.create(task='gigs035',details={'limit':limit})
    stats={'sources':0,'seen':0,'published':0,'held':0,'rejected':0,'duplicates':0,'failures':0,'new_qualified':0,'thread_cpu_ms':0}
    try:
        attempts=last_attempts();sources=JobSource.objects.filter(enabled=True,terms_checked_at__isnull=False,access_method__in=ADAPTERS)
        sources=sorted(sources,key=lambda s:((attempts[s.pk].finished_at or attempts[s.pk].started_at) if s.pk in attempts else (s.last_success or now-timedelta(days=36500)),s.pk))
        for source in sources:
            if stats['sources']>=limit or settings_now()['paused']:break
            prior=attempts.get(source.pk)
            if not due(source,prior,now,settings['interval_hours'],force):continue
            stats['sources']+=1
            event=MaintenanceRun.objects.create(task=SOURCE,details={'source_id':source.pk})
            details={'source_id':source.pk};cpu_start=thread_time_ns()
            try:
                result=refresh_source(source,allow_potential=settings['allow_potential'])
                for k,v in result.items():stats[k]+=v
                details.update(result,failures=0);event.status='success'
            except Exception as exc:
                stats['failures']+=1;details['failures']=(prior.details.get('failures',0) if prior and prior.status=='failed' else 0)+1
                source.last_error=type(exc).__name__+': '+str(exc)[:160];source.save(update_fields=['last_error']);event.status='failed'
            finally:
                details['thread_cpu_ms']=max(0,(thread_time_ns()-cpu_start)//1000000);stats['thread_cpu_ms']+=details['thread_cpu_ms'];details['cpu_ms_per_new_qualified']=details['thread_cpu_ms']/details['new_qualified'] if details.get('new_qualified') else None
                event.finished_at=timezone.now();details['elapsed_ms']=max(0,int((event.finished_at-event.started_at).total_seconds()*1000));event.details=details;event.save(update_fields=['finished_at','status','details'])
        stats['expired']=JobOpportunity.objects.filter(active=True,deadline__lt=now).update(active=False)
        # Archive stale jobs only after a recent successful source refresh, not during an outage.
        stats['stale']=JobOpportunity.objects.filter(active=True,source__enabled=True,source__last_success__gte=now-timedelta(days=7),last_verified__lt=now-timedelta(days=45)).update(active=False)
        stats['active']=JobOpportunity.objects.filter(active=True,source__enabled=True,reported_closed=False).count()
        run.status='partial' if stats['failures'] else 'success'
    except Exception:
        run.status='failed';raise
    finally:
        run.finished_at=timezone.now();run.details=stats;run.save(update_fields=['finished_at','status','details'])
    return stats
