"""Multi-provider discovery. Search requests are budgeted persistently before network calls."""
import os,hashlib
from datetime import date,timedelta
from urllib.error import HTTPError
from django.utils import timezone
from .models import MaintenanceRun,JobCandidate
from .discover_boards035 import candidate,QUERIES
from .source_registry035 import register_leads
from .search038 import PROVIDERS,PLATFORMS,vacancy_link,search

CATEGORIES=('customer support','technical support','virtual assistant administration','accounting finance','marketing social media','design writing translation','AI data annotation evaluation','research education tutoring','engineering agriculture environment','software developer QA testing','paid internship graduate trainee','NGO operations','SIWES industrial attachment','NYSC graduate entry level','public health laboratory assistant','legal research assistant','retail operations logistics','education student support','renewable energy technician','creative media production')
REGIONS=('worldwide remote','Africa remote','Nigeria','China 全球远程 招聘 初级','Japan リモート 未経験歓迎','South Korea 원격 근무 신입','India remote','Singapore remote','Philippines remote','Malaysia remote','Vietnam remote','Indonesia remote','Pakistan remote','Bangladesh remote','Taiwan remote','Hong Kong remote','Germany Remote Arbeit Berufseinsteiger','France travail à distance débutant','Spain trabajo remoto sin experiencia','Brazil trabalho remoto iniciante','Argentina trabajo remoto','Mexico trabajo remoto','United States international remote','Canada worldwide remote','United Kingdom worldwide remote','Netherlands remote','Poland remote','UAE وظائف عن بعد','Saudi Arabia remote','Turkey remote','Israel remote','Australia remote','New Zealand remote','South Africa remote','Kenya remote','Egypt remote','Ghana remote','West Africa','Lagos Nigeria','Abuja Nigeria','Italy lavoro da remoto neolaureati','Russia удаленная работа без опыта','Indonesia kerja jarak jauh lulusan baru','Turkey uzaktan çalışma yeni mezun','Netherlands starters thuiswerken','Poland praca zdalna bez doświadczenia','Portugal trabalho remoto primeiro emprego','Vietnam làm việc từ xa không yêu cầu kinh nghiệm','India पूरी तरह रिमोट अनुभव आवश्यक नहीं','East Africa kazi ya mbali uzoefu hauhitajiki','Sweden helt på distans ingen erfarenhet krävs','Ukraine повністю дистанційна робота без досвіду')
TASK='gigs038_search_attempt'
AI_QUERIES=tuple(('structured',host) for host in PLATFORMS)

def query_plan(day,limit=4,offset=0):
    # Co-prime strides avoid exhausting one market or ATS before visiting others.
    start=day.toordinal()*17+offset
    return [(*QUERIES[(start+i)%len(QUERIES)], CATEGORIES[((start+i)//len(QUERIES)+7*(start+i))%len(CATEGORIES)],REGIONS[(start+11*i)%len(REGIONS)]) for i in range(limit)]

def provider_plan(day,limit,offset,priority_categories=()):
    n_ai=(limit//4 + int(limit%4>0 and offset%4==0)) if limit else 0
    q=query_plan(day,limit-n_ai,offset)
    from .career_scale_r80 import priority_region
    q=[(provider,domain,category,priority_region(offset+i,region)) for i,(provider,domain,category,region) in enumerate(q)]
    for i,cat in enumerate(priority_categories[:len(q)//3]):
        prov,domain,_,region=q[i];q[i]=(prov,domain,cat,region)
    for i in range(n_ai):
        prov,domain=AI_QUERIES[(day.toordinal()+i+offset)%len(AI_QUERIES)]
        q.append((prov,domain,'paid AI training data annotation generalist entry level project',REGIONS[(day.toordinal()+i)%len(REGIONS)]))
    return q

from cwic.career_ai_r139 import bounded_review_batch,select_search_term

@bounded_review_batch
def discover_rotating(priority_categories=(), per_tick=16):
    from accounts.worker_run056y import checkpoint
    from .parallel046 import fetch_group
    from .automation_control035 import settings_now
    now=timezone.now();today=now.replace(hour=0,minute=0,second=0,microsecond=0)
    report={};lanes=[];queued=registered=known=0;distinct=set();waves=0;term_considered=False
    for offset,(service,(env_key,day_cap,month_cap)) in enumerate(PROVIDERS.items()):
        key=os.environ.get(env_key,'').strip()
        if not key:continue
        if service=='brave' and os.environ.get('CAMPUS_WALK_BRAVE_ENABLED','0')!='1':
            report[service]={'skipped':'Paid Brave provider disabled by default'};continue
        cap=max(0,min(day_cap,int(os.environ.get('CAMPUS_WALK_'+service.upper()+'_DAILY_LIMIT',str(day_cap)))))
        if service=='brave':cap=min(cap,int(os.environ.get('CAMPUS_WALK_SEARCH_DAILY_LIMIT','4')))
        attempts=MaintenanceRun.objects.filter(task=TASK,details__provider=service)
        latest=(MaintenanceRun.objects.filter(task__in=[TASK,'career_m04_search_attempt'],details__provider=service) if service=='tavily' else attempts).order_by('-pk').first()
        if latest and latest.status=='failed' and latest.details.get('http_status') in (401,402,403,429) and latest.started_at>now-timedelta(hours=24):
            report[service]={'skipped':'Provider rate or credential backoff'};continue
        limit=max(0,min(cap-attempts.filter(started_at__gte=today).count(),month_cap-attempts.filter(started_at__gte=now-timedelta(days=31)).count()))
        limit=min(limit,max(1,min(32,int(per_tick))))
        cursor=attempts.count();stats={'requests':0,'failures':0,'matches':0,'request_limit':limit};report[service]=stats
        lanes.append({'service':service,'key':key,'cursor':cursor,'plans':iter(enumerate(provider_plan(now.date(),limit,offset*79+cursor,tuple(priority_categories)))),'stats':stats,'stopped':False})
    def fetch(item):
        # Only network and parsing in the thread. No ORM, no credential logging.
        lane,provider,domain,category,region,focus,event=item
        return list(search(lane['service'],lane['key'],f'{category} {region} {focus} jobs official application',domain))
    while not settings_now()['paused']:
        checkpoint()
        wave=[]
        for lane in lanes:
            if lane['stopped']:continue
            nxt=next(lane['plans'],None)
            if nxt is None:lane['stopped']=True;continue
            index,(provider,domain,category,region)=nxt;cursor=lane['cursor']
            focus=('entry level','junior','early career','graduate trainee','no experience required','apprentice','associate','training provided','first job','part time','contract','assistant')[(cursor+index)%12]
            if 'internship' in category:focus=('internship','graduate programme','paid','trainee')[(cursor+index)%4]
            if 'AI training' in category:focus='paid project'
            if (cursor+index)%12==11 and provider!='structured':category='remote internship volunteer research assistant';focus='fully remote Nigeria worldwide'
            # Refine at most one existing authorized non-structured query. No extra
            # provider request or new URL authority; provider credit checks still apply.
            original_category=category
            if not term_considered and provider!='structured':
                from .search_terms_r140 import candidates
                if candidates(category):
                    term_considered=True
                    from accounts.provider_credit_r94 import available_for_refinement
                    def current():
                        return available_for_refinement(lane['service']) and not settings_now()['paused'] and os.environ.get(PROVIDERS[lane['service']][0],'').strip()==lane['key'] and (lane['service']!='brave' or os.environ.get('CAMPUS_WALK_BRAVE_ENABLED','0')=='1')
                    alternative=select_search_term(category,current)
                    if alternative and alternative in candidates(category).splitlines() and current():
                        category=alternative;lane['stats']['ai_refined_queries']=1
            # Reserve before issuing a request; interrupted reservations consume quota conservatively.
            event=MaintenanceRun.objects.create(task=TASK,details={'provider':lane['service'],'domain':domain,'category':category,'region':region,'original_category':original_category,'ai_refined':category!=original_category})
            lane['stats']['requests']+=1
            wave.append((lane,provider,domain,category,region,focus,event))
        if not wave:break
        if len(wave)>1:waves+=1
        for item,(hits,error) in zip(wave,fetch_group(wave,fetch,width=3)):
            lane,provider,domain,category,region,focus,event=item;stats=lane['stats'];rows=[];leads={}
            try:
                if error is not None:raise error
                for url,title in hits:
                    if provider=='structured':
                        link=vacancy_link(url)
                        if not link or not link['url'].startswith('https://'+domain+'/'):continue
                        leads[link['url']]=(link,title);stats['matches']+=1
                        rows.append({'name':link['name'],'provider':'structured','base_url':link['root']})
                    else:
                        try:row=candidate(url,provider,domain)
                        except (ValueError,TypeError):continue
                        if row:rows.append(row);stats['matches']+=1
                for url,(link,title) in leads.items():
                    _,created=JobCandidate.objects.get_or_create(source_name='Search lead: '+link['name'],source_id=hashlib.sha256(url.encode()).hexdigest(),defaults={'employer':link['name'],'title':title or 'Unverified opportunity link','application_url':url,'review_status':'search_lead'})
                    queued+=created;distinct.add(url)
                r=register_leads(rows,False);registered+=r.get('new_leads',0);known+=r.get('known',0)
                event.details.update(matches=len(rows),job_links=len(leads));event.status='success'
            except Exception as exc:
                stats['failures']+=1;event.status='failed';event.details['error']=type(exc).__name__
                if isinstance(exc,HTTPError):
                    event.details['http_status']=exc.code;lane['stopped']=exc.code in (401,402,403,429)
                else:lane['stopped']=True
            finally:event.finished_at=timezone.now();event.save()
    return {'new_leads':registered,'known_leads':known,'providers':report,'new_unverified_job_links':queued,'distinct_job_links_found':len(distinct),'parallel_search_waves':waves,'note':'Search leads are not published vacancies.'}
