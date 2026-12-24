"""Read-only aggregate boards. No private record contents, provider calls or writes."""
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from .owner_filters056 import period, status_for, WINDOWS


def populate(board, filters, now, metric, raw_status):
    from . import models as a
    if board not in ('accounts','subscriptions','commissions','partners','support'):
        from cwic import models as m
    status=status_for(board,raw_status)
    rows=[]; headers=[]; chart=[]; trend=[]
    def scoped(qs, field):
        return qs.filter(**{field:filters['university']}) if filters['university'] else qs
    def snapshot(label, qs, target, basis='Current recorded snapshot; date window not applied'):
        metric(label,qs.count(),basis,target)
    def counts(qs, field, pairs, target, basis):
        total=qs.count()
        for key,label,condition in pairs:
            n=qs.filter(condition).count()
            chart.append({'key':key,'label':label,'count':n,'percent':round(100*n/total,1) if total else 0})
            metric(label,n,basis,target)
        if status:
            selected=next((condition for key,label,condition in pairs if key==status),None)
            if selected is not None:
                qs=qs.filter(selected)
        return qs
    def daily(qs,field):
        # Bounded output: all-time trends use the last 90 days, explicitly labelled.
        selected=filters if filters['window']!='all' else {**filters,'window':'90'}
        return list(period(qs,field,selected,now).annotate(day=TruncDate(field)).values('day').annotate(n=Count('pk')).order_by('day').values_list('day','n'))
    def binary(qs, field, true, false):
        return [(true,true.title(),Q(**{field:True})),(false,false.title(),Q(**{field:False}))]
    basis='Current status of records in selected creation window: '+WINDOWS[filters['window']]
    if board=='accounts':
        qs=a.StudentUser.objects.filter(is_staff=False)
        snapshot('Active students',qs.filter(is_active=True),'accounts_manage')
        snapshot('Verified active students',qs.filter(is_active=True,email_verified=True),'accounts_manage')
        snapshot('Lifetime complimentary accounts',qs.filter(complimentary_lifetime=True),'accounts_manage')
        cohort=period(qs,'date_joined',filters,now);metric('Registrations in window',cohort.count(),'Account creation timestamp','accounts_manage');trend=daily(qs,'date_joined')
    elif board=='subscriptions':
        qs=period(a.SubscriptionPayment.objects.all(),'created_at',filters,now)
        qs=counts(qs,'verified',binary(qs,'verified','verified','unverified'),'subscriptions_manage',basis)
        metric('Selected verified gross amount (NGN)',qs.filter(verified=True).aggregate(v=Sum('amount_ngn'))['v'] or 0,'Original verified payment amounts; not net revenue or bank settlement','payments')
        trend=daily(qs,'created_at')
        from .plan_rules056 import catalogue
        from datetime import timedelta
        from .policy_runtime_m09 import prospective_display
        _,_,config=prospective_display(a.CampusBusinessSettings.current(),now)
        cohort=period(a.SubscriptionPayment.objects.all(),'created_at',filters,now)
        for plan in catalogue(config):
            selected=cohort.filter(plan=plan['key']);paid=selected.filter(verified=True)
            n=selected.count();v=paid.count()
            metric(plan['label']+' verified record rate',f'{100*v/n:.1f}%' if n else 'No records','Verified payment records / recorded attempts in creation window; includes manual records; not visitor conversion','subscriptions_manage')
            metric(plan['label']+' recorded gross NGN',paid.aggregate(v=Sum('amount_ngn'))['v'] or 0,'Verified original amounts in creation window; before refunds and fees','payments')
            repeat=paid.order_by().values('user_id').annotate(n=Count('pk')).filter(n__gt=1).count()
            metric(plan['label']+' repeat purchasers',repeat,'Accounts with at least two verified records of this plan in selected creation window; not retention rate','growth')
            metric(plan['label']+' sales',('Enabled' if plan['enabled'] else 'Paused')+' · NGN '+str(plan['price_ngn']),'Current configuration; not historical prices','billing_policy')
        expiry=a.StudentUser.objects.filter(is_active=True,is_staff=False,email_verified=True,complimentary_lifetime=False,paid_until__gt=now,paid_until__lte=now+timedelta(days=30)).filter(Q(complimentary_until__isnull=True)|Q(complimentary_until__lte=now))
        due=expiry.count()
        metric('Paid access expiring in next 30 days',due,'Current recorded paid expiry; excludes active complimentary access; not guaranteed renewals','accounts_manage')
        if config.monthly_sales_enabled:
            metric('30-day renewal scenario (NGN)',due*config.monthly_price_ngn,'Illustration only: every expiring account buys one month at current price; not a prediction or recognized revenue','billing_policy')
    elif board=='commissions':
        qs=period(a.ReferralReward.objects.all(),'created_at',filters,now)
        qs=counts(qs,'paid_out',binary(qs,'paid_out','paid','pending'),'commissions_manage',basis)
        metric('Selected recorded gross reward amount (NGN)',qs.aggregate(v=Sum('amount_ngn'))['v'] or 0,'Original obligations before adjustments; not payout authorization','finance');trend=daily(qs,'created_at')
    elif board=='partners':
        qs=a.ReferralPartner.objects.all();snapshot('Active partners',qs.filter(active=True),'partners_manage');snapshot('Commission-enabled active partners',qs.filter(active=True,commissions_enabled=True),'partners_manage')
        metric('New partners',period(qs,'created_at',filters,now).count(),'Partner creation timestamp','partners_manage');trend=daily(qs,'created_at')
    elif board=='support':
        qs=period(a.SupportTicket.objects.all(),'created_at',filters,now);qs=counts(qs,'is_resolved',binary(qs,'is_resolved','resolved','open'),'support_manage',basis);trend=daily(qs,'created_at')
    elif board=='devices':
        qs=period(m.TrustedDevice.objects.all(),'created_at',filters,now)
        qs=counts(qs,'revoked_at',[('active','Not revoked',Q(revoked_at__isnull=True)),('revoked','Revoked',Q(revoked_at__isnull=False))],'devices_manage',basis);trend=daily(qs,'created_at')
    elif board=='registry':
        snapshot('Universities',scoped(m.University.objects.all(),'code'),'registry_manage');snapshot('Academic units',scoped(m.AcademicUnit.objects.all(),'university__code'),'registry_manage');snapshot('Courses',scoped(m.AcademicCourse.objects.all(),'unit__university__code'),'registry_manage');snapshot('Active enrollments',scoped(m.CourseEnrollment.objects.filter(active=True),'course__unit__university__code'),'membership')
    elif board=='membership':
        qs=scoped(m.AcademicMembership.objects.all(),"unit__university__code");snapshot('Verified memberships',qs.filter(verified=True),'membership_manage');snapshot('Unverified memberships',qs.filter(verified=False),'membership_manage');metric('Records last updated in window',period(qs,'updated_at',filters,now).count(),'Last update, not membership creation','membership_manage');trend=daily(qs,'updated_at')
    elif board=='circles':
        qs=scoped(m.Circle.objects.all(),"university__code");snapshot('Active circles',qs.filter(active=True),'circles_manage');snapshot('Recorded memberships',scoped(m.CircleMembership.objects.all(),'circle__university__code'),'circles_manage');metric('Circles created in window',period(qs,'created_at',filters,now).count(),'Circle creation timestamp; no private content','circles_manage');trend=daily(qs,'created_at')
    elif board=='worklife':
        qs=m.WorkLifeTool.objects.all();snapshot('Active tools',qs.filter(active=True),'worklife_manage');snapshot('Inactive tools',qs.filter(active=False),'worklife_manage');headers=['Category','Active records'];rows=list(qs.filter(active=True).values('category').annotate(n=Count('pk')).order_by('-n','category').values_list('category','n')[:100])
        run=m.OperationRun.objects.filter(task='worklife').first()
        if run:
            metric('Consecutive refresh failures',run.failures,'Latest scheduler state; not live link health','operations')
        health=m.OperationRun.objects.filter(task='worklife_link_health',last_success__isnull=False).first()
        if health:
            for key,label in [('checked','Links checked'),('reachable','Reachable'),('missing','Missing'),('redirect','Redirects'),('unknown','Unknown'),('invalid','Invalid')]:
                metric(label,health.summary.get(key,0),'Last bounded HEAD batch only; no automatic removals','operations')
        history=period(m.WorkLifeLinkDay056.objects.all(),'checked_at',filters,now)
        for state in ('reachable','missing','redirect','unknown','invalid'):
            metric('Recorded link-days: '+state,history.filter(status=state).count(),'Latest observation per link per UTC day; not current live availability','operations')
    elif board in ('opportunity_sources','institution_sources'):
        model=m.OpportunitySource if board=='opportunity_sources' else m.InstitutionalNoticeSource
        qs=model.objects.all();
        if board=="institution_sources":qs=scoped(qs,"university__code")
        snapshot('Approved sources',qs.filter(approved=True),board+'_manage');snapshot('Sources with recorded failures',qs.filter(failures__gt=0),board+'_manage');metric('Sources last successful in window',period(qs,'last_success',filters,now).count(),'Last recorded success; not current availability',board+'_manage');trend=daily(qs,'last_success')
        if board=='opportunity_sources':
            snapshot('Automatically qualified',qs.filter(auto_managed=True,approved=True,owner_blocked=False,permission_expires__gt=now),board+'_manage')
            snapshot('Awaiting automatic qualification',qs.filter(auto_managed=True,approved=False,owner_blocked=False),board+'_manage')
            snapshot('Owner blocked',qs.filter(owner_blocked=True),board+'_manage')
    elif board=='opportunity_records':
        qs=m.Opportunity.objects.all();snapshot('Published records',qs.filter(published=True),'opportunity_records_manage');snapshot('Published with elapsed deadline',qs.filter(published=True,deadline__lte=now),'opportunity_records_manage');metric('Verified in window',period(qs,'verified_at',filters,now).count(),'Verification timestamp; not fresh external verification','opportunity_evidence');trend=daily(qs,'verified_at')
    elif board=='opportunity_evidence':
        qs=m.OpportunityEvidence.objects.all();snapshot('Evidence requiring recheck',qs.filter(next_due__lte=now),'opportunity_evidence_manage');metric('Evidence checked in window',period(qs,'checked_at',filters,now).count(),'Last check timestamp','opportunity_evidence_manage');trend=daily(qs,'checked_at')
    else: return None
    return {'table056':rows,'table_headers056':headers,'chart056':chart,'trend056':trend,'status056':status}
