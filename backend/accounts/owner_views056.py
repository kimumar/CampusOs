"""Read-only dashboards over existing records; no configuration or privilege changes."""
from datetime import timedelta
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden, Http404
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.db.models import Count, Q, F
from .owner_navigation056 import available, matches
from .owner_filters056 import parse, period, WINDOWS, status_for, ACADEMIC_SCOPE
from .owner_analytics056 import populate
from .models import StudentUser, ReferralAttribution, ReferralLinkVisit, SubscriptionPayment, ReferralPartner


def owner(request):
    return request.user.is_active and request.user.is_staff and request.user.is_superuser

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def directory(request):
    if not owner(request): return HttpResponseForbidden()
    query=request.GET.get('q','').strip()[:100]
    return render(request,'accounts/owner_directory056.html',{'query':query,'result_keys':[b.key for b in available(settings.CWIC_CANDIDATE_ENABLED,settings.CW_OWNER_MFA_REQUIRED,settings.CW_TRUST_ENABLED) if matches(b,query) and (b.key!='reports' or request.user.email_verified)]})

@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def domain(request, board):
    if not owner(request): return HttpResponseForbidden()
    now=timezone.now(); rows=[]; table=[]; budget=None; table_headers=[]
    filters=parse(request.GET); chart=[]; trend=[]; status=status_for(board,request.GET.get("status","")); extra={}
    registered=next((b for b in available(settings.CWIC_CANDIDATE_ENABLED,settings.CW_OWNER_MFA_REQUIRED,settings.CW_TRUST_ENABLED) if b.route=="cw_owner_domain056" and b.args==(board,)),None)
    if not registered: raise Http404()
    if board in ACADEMIC_SCOPE and filters["university"]:
        from cwic.models import University
        if not University.objects.filter(code=filters["university"]).exists():raise Http404("University not found")
    def metric(label,value,basis,target):
        rows.append(dict(label=label,value=value,basis=basis,target=target))
    if board=='release_gate':
        from cwic.release_gate056 import GATES, observed_status
        metric('Development','Available','Source and isolated checks do not authorize deployment','readiness')
        metric('Staging','Isolated validation','Synthetic CI; separate staging installation must be verified','readiness')
        observation=observed_status(now)
        metric('Candidate commit',observation['commit'],'Optional explicitly configured candidate identity','readiness')
        metric('Observed evidence state',observation['state'],'Read-only observation; only the production server may authorize deployment','security')
        metric('Required evidence gates',len(GATES),'Exact-commit owner-attested evidence; no independently inferred test success','readiness')
        table_headers=['Observed release blockers']
        table=[(blocker,) for blocker in observation['blockers']]
    elif board=='growth':
        cohort=period(StudentUser.objects.filter(is_staff=False,is_active=True,email_verified=True),"date_joined",filters,now)
        n=cohort.count(); paid=period(SubscriptionPayment.objects.filter(user__in=cohort,verified=True),"verified_at",filters,now).values("user_id").distinct().count()
        metric('New verified accounts',n,'Currently active non-staff accounts created in selected window','accounts')
        metric('Cohort with recorded payment',paid,'Distinct cohort accounts with verified payment in selected window','subscriptions')
        metric('Recorded referral visits',period(ReferralLinkVisit.objects.all(),"first_seen",filters,now).count(),'Recorded visits in selected window, not necessarily unique people','referral')
        metric('Referral attributions',period(ReferralAttribution.objects.all(),"created_at",filters,now).count(),'Recorded attributions in selected window','partners')
        metric('Registered partners',ReferralPartner.objects.count(),'Current snapshot; all recorded partners','partners')
        from .models import StudentReferralAttribution, StudentCommissionM01
        from cwic.models import RepresentativeGrant, AcademicMembership
        student_referrals=period(StudentReferralAttribution.objects.filter(user__is_staff=False), 'created_at', filters, now)
        metric('Ordinary student attributions',student_referrals.count(),'Recorded initial student referral attributions; not proof of a payment','accounts')
        metric('Verified referred accounts',student_referrals.filter(user__email_verified=True,user__is_active=True).count(),'Attributed accounts currently verified and active','accounts')
        metric('Referrers with recorded commission entries',period(StudentCommissionM01.objects.filter(receipt__sandbox=False),'created_at',filters,now).values('referrer_id').distinct().count(),'Non-sandbox commission records; not settled cash or payout authorization','commerce_m01')
        metric('Current verified academic memberships',AcademicMembership.objects.filter(verified=True).count(),'Global current verified scope, not a measure of engagement','membership')
        metric('Legacy class grant flags',RepresentativeGrant.objects.filter(active=True,expires_at__gt=now).count(),'Legacy flags only; not verified class publishing authority. Review exact classes in Owner Control.','representatives')
        from .models import GrowthEnrollmentM03, GrowthConsentM03, GrowthFocusM03
        metric('Students with server goals',GrowthEnrollmentM03.objects.filter(user__is_active=True,user__is_staff=False).values('user_id').distinct().count(),'Distinct accounts with personal server goals; not verified learning','growth')
        metric('Consent-based retention participants',GrowthConsentM03.objects.filter(opted_in=True,user__is_active=True,user__email_verified=True,user__is_staff=False).count(),'Current explicit in-app opt-in; no external messages','growth')
        metric('Completed server-timed focus blocks',period(GrowthFocusM03.objects.filter(state='complete',user__is_staff=False),'finished_at',filters,now).count(),'Elapsed focus blocks, not proof of academic achievement or reward eligibility','growth')
        from .growth_intelligence056 import renewal_observations
        for plan,n_due,n_cont,share in renewal_observations(filters,now):
            metric(plan.title()+' observed continuation',f'{n_cont} / {n_due} ({share}%)' if n_due else 'No mature intervals','Verified next service interval begins within seven days of prior end; complete follow-up only; counts intervals, not users; any recorded reversal at report cutoff excluded from both intervals; historical rights not reconstructed','subscriptions')
        budget={'label':'Selected cohort with recorded payment','value':round(100*paid/n,1) if n else None,'max':100,'unit':'%','basis':'Recorded payment share, not retention or renewal.'}
    elif board=='academic':
        from cwic import models as m
        for label,qs,basis,target in [
            ('Universities',m.University.objects.all(),'Current snapshot; registered universities','registry'),
            ('Courses',m.AcademicCourse.objects.all(),'Current snapshot; registered course records','registry'),
            ('Verified memberships',m.AcademicMembership.objects.filter(verified=True),'Current snapshot; verified academic scope records','membership'),
            ('Current notices',m.Announcement.objects.filter(withdrawn=False,expires_at__gt=now),'Not withdrawn and not expired','notices'),
            ('Active circles',m.Circle.objects.filter(active=True),'Active circle records; no private study content','circles'),
            ('Legacy representative flags',m.RepresentativeGrant.objects.filter(active=True,expires_at__gt=now),'Legacy flags only, not publishing authority','representatives'),
            ('Active WorkLife tools',m.WorkLifeTool.objects.filter(active=True),'Active catalogue entries','worklife')]:
            if filters["university"]:
                paths={"Universities":"code","Courses":"unit__university__code","Verified memberships":"unit__university__code","Current notices":"university__code","Active circles":"university__code","Active representatives":"unit__university__code"}
                if label in paths: qs=qs.filter(**{paths[label]:filters["university"]})
                else: basis += "; global catalogue (not university scoped)"
            metric(label,qs.count(),basis,target)
    elif board=='opportunities':
        from cwic.models import Opportunity,OpportunityApplication,OpportunitySource
        from cwic.career_visibility056 import visible
        from cwic.career_rules056 import FUNDING_LABELS
        metric('Published records',Opportunity.objects.filter(published=True).count(),'Publication flag only, not a live eligibility guarantee','opportunity_records')
        active=visible(now)
        metric('Currently visible verified opportunities',active.count(),'Current visibility policy; unknown deadlines included','opportunity_evidence')
        metric('Unapproved discovered feed leads',OpportunitySource.objects.filter(approved=False).exclude(lead_origin='').count(),'Awaiting qualification or a matching permission policy','opportunity_sources')
        from cwic.opportunity_bootstrap056aa import MARKER,editorial_data
        from cwic.autonomous_opportunities056 import policies
        from collections import Counter
        try:digests=[p['digest'] for p in policies(now) if p['domain']=='opportunities']
        except (ValueError,TypeError,KeyError):digests=[]
        evidence=active.filter(assessment__status='confirmed',assessment__source__approved=True,assessment__source__owner_blocked=False,assessment__checked_at__gte=now-timedelta(days=7),assessment__checked_at__lte=now).filter(Q(assessment__source__auto_managed=False)|Q(assessment__source__permission_expires__gt=now,assessment__source__permission_digest__in=digests,assessment__verified_permission_digest=F('assessment__source__permission_digest')))
        editorial_counts=Counter(data['funding_status'] for item in active.filter(evidence__startswith=MARKER,assessment__isnull=True) if (data:=editorial_data(item,now)))
        for key,label in FUNDING_LABELS.items():
            if key!='unknown':metric(label,evidence.filter(assessment__funding_status=key).count()+editorial_counts[key],'Current official-page or reviewed editorial funding evidence; individual award not guaranteed','opportunity_evidence')
        metric('Approved discovery sources',OpportunitySource.objects.filter(approved=True,owner_blocked=False).count(),'Recorded approval','opportunity_sources')
        metric('Automatically approved sources',OpportunitySource.objects.filter(approved=True,auto_managed=True,owner_blocked=False,permission_expires__gt=now).count(),'Publisher qualification record; scope rechecked at retrieval','opportunity_sources')
        metric('Automatic qualification backlog',OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False).count(),'Waiting for permitted evidence or recovery','opportunity_sources')
        metric('Permission-waiting sources',OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False,qualification_due__isnull=True).count(),'Requires documented publisher scope; no retrieval while waiting','opportunity_sources')
        metric('Qualification due now',OpportunitySource.objects.filter(auto_managed=True,owner_blocked=False,qualification_due__lte=now).count(),'Scheduled qualification or renewal; not publication','opportunity_sources')
        metric('Owner-blocked sources',OpportunitySource.objects.filter(owner_blocked=True).count(),'Never auto-reactivated','opportunity_sources')
        metric('Opportunity inventory shortfall',max(0,1000-active.count()),'Objective of 1,000 visible opportunities; no lowered verification standards','sources')
        metric('Overdue approved discovery sources',OpportunitySource.objects.filter(approved=True,owner_blocked=False,next_due__lte=now).count(),'Current due queue, not a failure count','opportunity_sources')
        metric('Approved sources with recorded errors',OpportunitySource.objects.filter(approved=True,owner_blocked=False,failures__gt=0).count(),'Current recovery backlog','opportunity_sources')
        from cwic.models import OperationRun
        for task in ('opportunity_discovery','opportunity_verification'):
            run=OperationRun.objects.filter(task=task).first()
            if run:
                metric(task+' latest bounded run',str(run.summary)[:600],'Recorded task counters and thread CPU where instrumented; monetary cost not measured','sources')
        qs=period(OpportunityApplication.objects.all(),'updated_at',filters,now)
        metric('Tracked applications updated in window',qs.count(),'Last update timestamp, not historical status transitions','opportunities')
        table_headers=['Recorded application status','Count']; table=list(qs.values('status').annotate(n=Count('pk')).order_by('status').values_list('status','n'))
        total=sum(n for _,n in table)
        chart=[{'key':k,'label':k.title(),'count':n,'percent':round(100*n/total,1) if total else 0} for k,n in table if status_for(board,k)]
        if status: table=[(k,n) for k,n in table if k==status]
    elif board=='knowledge':
        from cwic.models import DailyInsight056,KnowledgeSnapshot056,OperationRun
        from cwic.knowledge056 import configured,current
        from cwic.knowledge_rules056 import eligible
        try: grants={g['key']:g for g in configured(now)}; configuration='Configured' if grants else 'No active grants'
        except (ValueError,TypeError,OverflowError):grants={};configuration='Invalid configuration'
        metric('Publisher configuration',configuration,'Explicit publisher short-text permission required; no inferred grants','sources')
        metric('Active configured feeds',len(grants),'Current configuration snapshot','sources')
        metric('Fresh publisher-reported briefs',len(current(now)),'Dated authorized publisher reports; not independent factual corroboration','knowledge_review')
        metric('Owner-approved unexpired records',DailyInsight056.objects.filter(approved=True,published_at__lte=now,expires_at__gt=now).count(),'Stored flag and dates; API applies further content validation','knowledge_review')
        run=OperationRun.objects.filter(task='knowledge_refresh').first()
        metric('Last successful refresh',run.last_success if run else None,'Recorded scheduled execution; not proof of independent news verification','task_health')
        snapshots={s.feed_key:s for s in KnowledgeSnapshot056.objects.filter(feed_key__in=grants)}
        table_headers=['Publisher','Latest state','Checked at','Accepted rows','Rejected rows']
        for key,g in grants.items():
            snap=snapshots.get(key)
            state='Awaiting retrieval' if snap is None else ('Fresh' if eligible(snap,g,now) else 'Unavailable or stale')
            table.append((g['publisher'],state,snap.checked_at if snap else None,len(snap.rows) if snap and isinstance(snap.rows,list) else 0,snap.rejected if snap else 0))
    elif board=='task_health':
        from cwic.operations_intelligence056 import task_health
        data=task_health(now)
        for state in ('running','abandoned lease','retry due','retry waiting','overdue','not yet recorded','not yet successful','disabled','paused','scheduled'):
            metric(state.title(),sum(r['state']==state for r in data),'Current scheduler snapshot, not proof of live worker health','operations')
        table_headers=['Task','State','Failures','Last success (UTC)','Next due (UTC)','Error class']
        table=[(r['task'],r['state'],r['failures'],r['last_success'] or 'None',r['next_due'] or 'None',r['error_class']) for r in data]
    elif board=='briefing':
        from cwic.models import OperationRun
        run=OperationRun.objects.filter(task='briefing',last_success__isnull=False).first()
        metric('Latest successful briefing',run.last_success.isoformat() if run else None,'Recorded scheduler completion; no briefing if worker has never succeeded','task_health')
        if run:
            metric('Release evidence at briefing',run.summary.get('diagnostics',{}).get('release_gate',{}).get('state'),'Recorded read-only observation; not deployment authorization','release_gate')
            for section,key,label,target in [('overview','failed_tasks','Failed tasks','task_health'),('overview','overdue_unleased_tasks','Overdue tasks','task_health'),('governance','older_7_days','Pending governance over seven days','governance_health'),('governance','pending_safeguarding','Pending safeguarding','governance_health'),('event_health','dead','Dead operational receipts','events'),('event_health','not_enrolled','Unenrolled operational events','events'),('operational','old_open_support','Open support over seven days','support')]:
                metric(label,run.summary.get(section,{}).get(key),'At recorded briefing, not current state',target)
            for key,label,target in [('recovery_older_24h','Recovery observations over 24 hours','recovery'),('replay_pending','Unverified approved replays','approvals'),('gigs_source_errors','Recruitment sources with recorded errors','jobs')]:
                metric(label,run.summary.get('diagnostics',{}).get(key),'At recorded briefing, not current state',target)
    elif board=='governance_health':
        from cwic.operations_intelligence056 import governance_health
        data=governance_health(now)
        for key,label in [('pending','Pending requests'),('older_7_days','Pending over seven days'),('older_30_days','Pending over thirty days'),('pending_deletion','Pending deletion requests'),('pending_safeguarding','Pending safeguarding requests'),('open_reports','Unresolved reports')]:
            metric(label,data[key],'Current recorded backlog; age flags are operational indicators, not legal deadlines','governance')
        metric('Withdrawn requests',data['withdrawn_requests'],'Recorded student withdrawals; not rights fulfillment','governance')
        table_headers=['Request kind','Pending'];table=[(r['kind'],r['n']) for r in data['by_kind']]
    elif board=='diagnostics':
        from cwic.diagnostics056 import diagnostic_snapshot
        data=diagnostic_snapshot(now)
        metric('Release evidence observation',data['release_gate']['state'],'Informational candidate readiness; no deployment authority','release_gate')
        metric('Autopilot cycle',data['autopilot']['state'],'Recorded start/completion; not independent proof of process liveness','task_health')
        metric('Recruitment heartbeat',data['gigs']['state'],'Existing worker heartbeat evidence; database outage may also cause staleness','jobs')
        for k,v in data['resources'].items():
            metric(k.replace('_',' ').title(),v,'Visible cgroup v2 mount sample; not necessarily effective process limits' if k.startswith('cgroup_') else 'Local host sample, not production capacity guarantee','resources')
        for k,v in data['finance'].items():
            metric(k.replace('_',' ').title(),v,'Recorded provider clearing ledger balance in kobo, not verified provider cash' if k=='recorded_provider_clearing_net_kobo' else 'Recorded finance exception count, no automatic payment repair','finance')
        metric('Recruitment sources with recorded errors',data['gigs_source_errors'],'Current source records','jobs')
        metric('Unapproved opportunity sources',data['opportunity_sources_unapproved'],'Current source records, not necessarily errors','opportunity_sources')
        metric('Dead operational receipts',data['events']['dead'],'Current aggregate consumer backlog','events')
        metric('Due operational receipts',data['events']['due'],'Current aggregate consumer backlog','events')
        metric('Events awaiting enrollment',data['events']['not_enrolled'],'Current allowlisted event backlog','events')
        metric('Pending governance requests',data['governance']['pending'],'Current request backlog','governance_health')
        metric('Open recovery observations',data['recovery_open'],'Latest observed episode per task','recovery')
        metric('Unresolved task recoveries over 24 hours',data['recovery_older_24h'],'Escalation indicator; no automatic privilege or payment actions','recovery')
        metric('Support open over seven days',data['support_older_7_days'],'Recorded unresolved support backlog','support')
        metric('Remaining recorded budget (kobo)',data['budget'].get('remaining_kobo'),'Recorded ledger basis; not commitments or bank balance','resources')
        metric('Unverified approved replays',data['replay_pending'],'Awaiting receipt completion; may have failed again','approvals')
    elif board=='recovery':
        from cwic.models import TaskRecovery056,ReplayApproval056,OperationRun
        episodes=TaskRecovery056.objects.all()
        metric('Open task recovery observations',episodes.filter(verified_at__isnull=True).count(),'Latest episode per task; disabled tasks are not automatically resolved','task_health')
        metric('Verified latest task recoveries',episodes.filter(verified_at__isnull=False).count(),'Later recorded successful execution, not full functional correctness','task_health')
        metric('Verified approved replays',ReplayApproval056.objects.filter(verified_at__isnull=False).count(),'Post-approval completed aggregate receipt','events')
        metric('Unverified approved replays',ReplayApproval056.objects.filter(verified_at__isnull=True).count(),'May be pending or failed again','approvals')
        run=OperationRun.objects.filter(task='recovery_verification',last_success__isnull=False).first()
        metric('Corrupt cache slots removed in last successful sweep',run.summary.get('corrupt_cache_removed') if run else None,'Disposable public cache only; no source permission changes','sources')
        metric('Cache slot absence verified in transaction',run.summary.get('absence_verified_in_transaction') if run else None,'Same sweep; no claim of renewed external source availability','sources')
        table_headers=['Task','Observed diagnosis','Observed at','Verified at','Later success']
        table=list(episodes.order_by('-observed_at').values_list('task','diagnosis','observed_at','verified_at','success_at')[:100])
        extra['replays056']=list(ReplayApproval056.objects.order_by('-approved_at').values_list('receipt_id','approved_at','receipt__status','verified_at')[:100])
    elif board=='approvals':
        from cwic.diagnostics056 import approval_counts,replay_candidates
        from cwic.models import InstitutionalNoticeCandidate
        data=approval_counts()
        for key,label,target in [('payouts','Open payout orders','finance'),('provider_cases','Provider cases for review','finance'),('governance','Pending governance requests','governance'),('reports','Unresolved moderation reports','governance'),('incidents','Open security incidents','incidents' if settings.CW_TRUST_ENABLED and settings.CW_OWNER_MFA_REQUIRED else 'governance_health'),('dead_receipts','Dead event receipts','events')]:
            metric(label,data[key],'Existing authoritative queue; not a new approval or execution',target)
        metric('Institutional notices for review',InstitutionalNoticeCandidate.objects.filter(status='review',source__approved=True).count(),'Existing review queue','notices')
        candidates=replay_candidates()
        metric('Eligible aggregate replay candidates',candidates.count(),'Supported version-one aggregate receipts only, one approved retry per receipt','recovery')
        extra['replay_candidates056']=list(candidates.values_list('pk','event__kind','attempts','last_error')[:50])
        extra['replay_enabled056']=settings.CW_OWNER_MFA_REQUIRED
    elif board=='events':
        from cwic.models import EventDelivery056
        counts=list(period(EventDelivery056.objects.all(),'event__created_at',filters,now).values('consumer','status').annotate(count=Count('pk')).order_by('consumer','status')); table_headers=['Consumer','Status','Receipts']; table=[(x['consumer'],x['status'],x['count']) for x in counts]
        for label,state in [('Pending','pending'),('Running','running'),('Completed','done'),('Dead-letter','dead')]:
            metric(label,sum(x['count'] for x in counts if x['status']==state),'Receipts of events created in selected window; current state, not historical state','operations')
        total=sum(x['count'] for x in counts)
        chart=[{'key':k,'label':k.title(),'count':sum(x['count'] for x in counts if x['status']==k),'percent':round(100*sum(x['count'] for x in counts if x['status']==k)/total,1) if total else 0} for k in ('pending','running','done','dead')]
        if status: table=[r for r in table if r[1]==status]
        from cwic.operations_intelligence056 import event_health
        health=event_health(now)
        metric('Operational events awaiting enrollment',health['not_enrolled'],'Current allowlisted event backlog','task_health')
        metric('Operational events due for processing',health['due'],'Current aggregate consumer backlog','task_health')
        from cwic.models import OperationalEventDay056
        from django.db.models import Sum
        daily=OperationalEventDay056.objects.filter(day__lte=now.date())
        if filters['window']!='all':daily=daily.filter(day__gte=(now-timedelta(days=int(filters['window']))).date())
        else:daily=daily.filter(day__gte=(now-timedelta(days=90)).date())
        trend=list(daily.values('day').annotate(n=Sum('count')).order_by('day').values_list('day','n')) if not status else []
    elif board=='resources':
        from cwic.owner_metrics055c import owner_metrics
        data=owner_metrics(now); b=data['budget']
        metric('Recorded infrastructure expense (kobo)',b.get('recorded_kobo'),b.get('basis','Recorded ledger only'),'finance')
        metric('All recorded operating expense (kobo)',b.get('total_operating_expense_kobo'),'Existing operating expense accounts; not the infrastructure ceiling','finance')
        metric('Infrastructure budget exceeded', 'Unknown' if 'over_cap' not in b else 'Yes' if b['over_cap'] else 'No','Based only on recorded ledger; not provider billing enforcement','finance')
        metric('Remaining recorded budget (kobo)',b.get('remaining_kobo'),b.get('basis','Recorded ledger only'),'finance')
        metric('Month-end run-rate projection (kobo)',b.get('run_rate_projection_kobo'),'Linear projection of recorded expense, not committed spending','finance')
        metric('Monthly infrastructure cap (kobo)',b.get('cap_kobo'),'Approved infrastructure cap, not current bank balance','finance')
        recorded=b.get('recorded_kobo'); projected=b.get('run_rate_projection_kobo'); cap=b['cap_kobo']
        warning='Unknown' if recorded is None else ('At/over ceiling' if recorded>=cap else ('Projection above ceiling' if projected is not None and projected>cap else ('Above 80% of ceiling' if recorded*5>=cap*4 else 'Below warning threshold')))
        metric('Infrastructure budget warning',warning,'Recorded ledger and run-rate only; unrecorded commitments and actual invoices not verified','finance')
        metric('Disk free (MiB)',data['disk_free_bytes']//1048576,'Current server filesystem measurement','readiness')
        metric('Support older than seven days',data['old_open_support'],'Open tickets older than seven days','support')
        from .infra_budget_r96 import current_budget, provider_evidence
        from .provider_credit_rules_r94 import CAPS, window, valid_policy
        from .models import ProviderCreditMonthR94, ProviderCreditDayR94
        from django.db import DatabaseError
        month, day = window(now)
        try:
            attested=current_budget(now)
            for field in ('actual_kobo','committed_kobo','reserved_kobo','tracked_pending_kobo','tracked_settled_kobo','matched_settled_kobo','ledger_overlap_kobo','actual_union_kobo','exposure_kobo','projected_kobo','remaining_kobo'):
                metric('Attested '+field.replace('_',' '),attested.get(field),attested['state'],'finance')
            metric('Attested budget warning','At/over ceiling' if attested.get('projected_kobo',0)>=cap else 'At least 80%' if attested.get('warning') else 'Below warning threshold' if attested['admission_allowed'] else 'Evidence required',attested['state'],'resources')
            metric('Optional spending admission','Within cap' if attested['admission_allowed'] else 'Blocked',attested['state'],'resources')
            policies = {p.provider: p for p in ProviderCreditMonthR94.objects.filter(month=month).select_related('approved_by')}
            today_counts = dict(ProviderCreditDayR94.objects.filter(month__month=month,day=day).values_list('month__provider','consumed'))
            table_headers=['Optional provider','Admission','Day attempted / cap','Month attempted / cap','Remaining attempts today']
            for provider in sorted(CAPS):
                policy=policies.get(provider)
                approved=policy.approved_by if policy else None
                enabled=bool(policy and policy.enabled and approved and approved.is_active and approved.is_staff and approved.is_superuser and approved.email_verified and valid_policy(provider,policy.daily_limit,policy.monthly_limit,policy.evidence,policy.zero_charge) and attested['admission_allowed'] and provider_evidence(policy,now))
                daily=today_counts.get(provider,0); monthly=policy.consumed if policy else 0
                remaining=max(0,min(policy.daily_limit-daily,policy.monthly_limit-monthly)) if enabled else 0
                table.append((provider,'Current owner evidence; capped' if remaining else ('Exhausted' if enabled else 'Blocked'),f'{daily} / {policy.daily_limit if policy else 0}',f'{monthly} / {policy.monthly_limit if policy else 0}',remaining))
            metric('Optional provider credit tracking','Available','Conservative attempt counts; not actual provider invoices or verified remaining balance','resources')
        except DatabaseError:
            metric('Optional provider credit tracking','Unavailable','Optional keyed calls fail closed when reservation storage is unavailable','resources')
        budget={'label':'Recorded monthly infrastructure budget use','value':b.get('recorded_kobo'),'max':b['cap_kobo'],'unit':' kobo','basis':b.get('basis','Recorded ledger only')}
    else:
        extra=populate(board,filters,now,metric,status)
        if extra is None: raise Http404()
    from .executive_rules_r175 import TOOLS
    extra['executive_tool']=next((key for key,spec in TOOLS.items() if spec.board==board),None)
    if board=='briefing':extra['executive_tool']='overview'
    trend_max = max((n for _,n in extra.get('trend056', trend)), default=0)
    return render(request,'accounts/owner_domain056.html',{'trend_max056':trend_max,'board_key':board,'metrics056':rows,'table056':table,'table_headers056':table_headers,'budget056':budget,'refreshed056':now,'chart056':chart,'trend056':trend,'status056':status,'window_label056':WINDOWS[filters['window']],**extra})
