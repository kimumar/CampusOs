"""Owner-only directory of actual registered destinations. No dynamic URLs or query forwarding."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Board:
    key: str
    title: str
    group: str
    route: str
    description: str
    related: tuple = ()
    cwic: bool = False
    args: tuple = ()
    mfa: bool = False
    trust: bool = False

BOARDS = (
    Board('executive_ai','Executive AI — read investigations','Executive','cw_owner_executive_r175','Bounded read-only knowledge, financial and operational evidence',('directory','finance','resources','task_health','commercial_r64','release_gate'),True),
    Board('commercial_r64','Commercial Centre','Financial','cw_owner_commercial_r64','Verified business partners, campaign packages and reviewed contract links',('business_m09','sponsorship_m05','finance'),mfa=True),
    Board('reliability_m19','System Reliability & Security','Operations','cw_owner_reliability_m19','Process metrics, isolated CI evidence and budget guard',('diagnostics','security','release_gate','resources'),mfa=True),
    Board('dashboard_m16','Synchronized Financial Intelligence','Financial','cw_owner_dashboard_m16','Versioned owner financial, subscription, ambassador, commercial and worker snapshots; read-only',('business_m09','finance','subscriptions','commissions','workers'),mfa=True),
    Board('business_m09','Business Configuration & Ambassador Planning','Financial','cw_owner_business_m09','Versioned financial planning, appointments and commercial leads; no live rewards',('commerce_m01','growth_campaigns_m03','sponsorship_m05'),mfa=True),
    Board('sponsorship_m05','Sponsorship Intelligence','Financial','cw_owner_sponsorship_m05','Institutional funding, funded seats, bank evidence and aggregate adoption',('finance','growth','representatives'),mfa=True),
    Board('growth_campaigns_m03','Campus growth campaigns','Executive','cw_owner_growth_campaigns_m03','Consent-based ambassadors and representative campaigns',('growth','representatives'),mfa=True),
    Board('questions_m02','Institutional Question Bank','Academic','cw_owner_questions_m02','Authorized course questions and publication review',mfa=True),
    Board('commerce_m01','Unified commerce evidence','Financial','cw_owner_commerce_m01','Provider receipt evidence, sandbox renewals and ordinary commission liabilities'),
    Board('home','Executive overview','Executive','campus_owner_dashboard','Students, payments, commissions and support',('growth','operations','finance','trust')),
    Board('directory','All intelligence boards','Executive','cw_owner_directory056','Search and switch between operational boards'),
    Board('operations','Autopilot & shared operations','Operations','cw_owner_operations','Worker runs, recorded exceptions and audits',('workers','diagnostics','recovery','approvals','task_health','briefing','resources','events','jobs','sources','finance','incidents'),True),
    Board('task_health','Autopilot task health','Operations','cw_owner_domain056','Recorded scheduler status, retry and overdue diagnosis',('operations','recovery','diagnostics','briefing','events','resources','readiness','knowledge'),True,('task_health',)),
    Board('briefing','Executive briefings','Executive','cw_owner_domain056','Daily, weekly, monthly and exceptional recorded briefings',('operations','diagnostics','recovery','approvals','task_health','governance_health','resources','growth','release_gate'),True,('briefing',)),
    Board('governance_health','Governance response intelligence','Security & governance','cw_owner_domain056','Aggregate pending rights and moderation review',('governance','support','briefing','task_health'),True,('governance_health',)),
    Board('diagnostics','System diagnostics','Operations','cw_owner_domain056','Local resource samples and cross-system health evidence',('operations','task_health','recovery','approvals','resources','jobs','opportunities','finance','governance_health','release_gate'),True,('diagnostics',)),
    Board('recovery','Recovery verification','Operations','cw_owner_domain056','Observed task failures and post-failure completion evidence',('diagnostics','task_health','events','approvals','briefing'),True,('recovery',)),
    Board('approvals','Central approval queue','Executive','cw_owner_domain056','Route reviews to their existing secure controls; bounded aggregate replay',('recovery','events','finance','governance','notices','incidents','support'),True,('approvals',)),
    Board('events','Event delivery','Operations','cw_owner_domain056','Recorded consumer status and retry exceptions',('operations','recovery','approvals','resources','readiness'),True,('events',)),
    Board('resources','Resources & budget','Operations','cw_owner_domain056','Recorded operating expenses and disk capacity',('operations','diagnostics','finance','reports','readiness'),True,('resources',)),
    Board('readiness','Engineering & launch readiness','Operations','cw_launch_readiness','Configuration checks and release gates',('release_gate','operations','resources','security','admin')),
    Board('release_gate','Intelligent Release Gate','Operations','cw_owner_domain056','Deployment evidence requirements and owner authorization boundary',('readiness','diagnostics','operations','security','approvals'),False,('release_gate',)),
    Board('workers','Worker Control Centre','Operations','cw_workers056y','Manual start, cooperative stop, explicit pause/resume and checkpoint evidence',('operations','task_health','diagnostics','recovery','approvals','resources','jobs','opportunity_status')),
    Board('opportunity_status','Campus Opportunities live inventory','Career','cw_opportunity_dashboard056y','Read-only publisher, API and verified inventory diagnostics',('jobs','opportunities')),
    Board('jobs','Campus Gigs Intelligence','Career','cw_job_intelligence035','Job inventory, adapters, discovery and evidence',('sources','opportunities','operations','readiness')),
    Board('opportunities','Campus Opportunities Intelligence','Career','cw_owner_domain056','Recorded opportunities and application activity',('jobs','sources','opportunity_records','opportunity_evidence','opportunity_sources','operations','academic','growth'),True,('opportunities',)),
    Board('sources','Universal Source Intelligence','Career','cw_owner_sources056','Approved source inventories and permission evidence',('jobs','opportunities','opportunity_sources','institution_sources','worklife','operations','events','knowledge'),True),
    Board('opportunity_records','Opportunity records','Career','cw_owner_domain056','Review recorded opportunities',('opportunities','sources','opportunity_records_manage'),True,('opportunity_records',)),
    Board('opportunity_records_manage','Opportunity records — manage','Career','admin:cwic_opportunity_changelist','Review recorded opportunities',('opportunities','sources','opportunity_records'),True),
    Board('opportunity_evidence','Opportunity evidence','Career','cw_owner_domain056','Verification records',('opportunities','sources','opportunity_evidence_manage'),True,('opportunity_evidence',)),
    Board('opportunity_evidence_manage','Opportunity evidence — manage','Career','admin:cwic_opportunityevidence_changelist','Verification records',('opportunities','sources','opportunity_evidence'),True),
    Board('opportunity_sources','Opportunity sources','Career','cw_owner_domain056','Approved discovery feeds',('opportunities','sources','opportunity_sources_manage'),True,('opportunity_sources',)),
    Board('opportunity_sources_manage','Opportunity sources — manage','Career','admin:cwic_opportunitysource_changelist','Approved discovery feeds',('opportunities','sources','opportunity_sources'),True),
    Board('academic','Academic & community intelligence','Academic','cw_owner_domain056','Aggregate registry and community records only',('registry','membership','notices','circles','representatives','worklife','knowledge'),True,('academic',)),
    Board('registry','Academic registry','Academic','cw_owner_domain056','Course registry and review',('academic','membership','notices','registry_manage'),True,('registry',)),
    Board('registry_manage','Academic registry — manage','Academic','admin:cwic_academiccourse_changelist','Course registry and review',('academic','membership','notices','registry'),True),
    Board('membership','Academic membership','Academic','cw_owner_domain056','Review academic scope',('academic','registry','representatives','membership_manage'),True,('membership',)),
    Board('membership_manage','Academic membership — manage','Academic','admin:cwic_academicmembership_changelist','Review academic scope',('academic','registry','representatives','membership'),True),
    Board('notices','Campus Connect notice review','Academic','cw_owner_notices','Review institutional notices before publishing',('academic','institution_sources','representatives','governance'),True),
    Board('institution_sources','Institutional feeds','Academic','cw_owner_domain056','Approved university notice sources',('notices','sources','institution_sources_manage'),True,('institution_sources',)),
    Board('institution_sources_manage','Institutional feeds — manage','Academic','admin:cwic_institutionalnoticesource_changelist','Approved university notice sources',('notices','sources','institution_sources'),True),
    Board('representatives','Representative invitations','Academic','cw_owner_invites','Issue or cancel invitations',('notices','membership','academic','sponsorship_m05'),True),
    Board('circles','Study Circles records','Academic','cw_owner_domain056','Review circle records',('academic','governance','circles_manage'),True,('circles',)),
    Board('circles_manage','Study Circles records — manage','Academic','admin:cwic_circle_changelist','Review circle records',('academic','governance','circles'),True),
    Board('worklife','WorkLife catalogue','Academic','cw_owner_domain056','Manage approved tools',('sources','academic','worklife_manage','operations'),True,('worklife',)),
    Board('worklife_manage','WorkLife catalogue — manage','Academic','admin:cwic_worklifetool_changelist','Manage approved tools',('sources','academic','worklife'),True),
    Board('finance','Finance & Accounting','Financial','cw_owner_finance','Bank matching, exceptions, fixed assets, evidence and approvals',('payments','reports','commissions','subscriptions','resources','sponsorship_m05'),True),
    Board('payments','Payment reconciliation','Financial','cw_paystack_audit035','Recorded provider reconciliation',('finance','subscriptions','reports','commissions')),
    Board('reports','Financial period reports','Financial','cw_owner_reports','Authorized recorded ledger exports',('finance','payments','resources'),True),
    Board('subscriptions','Subscription records','Financial','cw_owner_domain056','Review recorded subscription payments',('payments','finance','accounts','growth','subscriptions_manage','billing_policy','billing_history'),False,('subscriptions',)),
    Board('billing_policy','Subscription plan configuration','Financial','admin:accounts_campusbusinesssettings_changelist','Owner-controlled prices and plan availability; new sales only',('subscriptions','finance','growth','billing_history')),
    Board('billing_history','Plan availability audit','Financial','admin:accounts_planavailabilityrevision056_changelist','Recorded owner plan activation and retirement changes',('billing_policy','subscriptions','finance')),
    Board('subscriptions_manage','Subscription records — manage','Financial','admin:accounts_subscriptionpayment_changelist','Review recorded subscription payments',('payments','finance','accounts','growth','subscriptions')),
    Board('commissions','Commission ledger','Financial','cw_owner_domain056','Review recorded reward obligations',('finance','partners','growth','payments','commissions_manage'),False,('commissions',)),
    Board('commissions_manage','Commission ledger — manage','Financial','admin:accounts_referralreward_changelist','Review recorded reward obligations',('finance','partners','growth','payments','commissions')),
    Board('partners','Partner administration','Financial','cw_owner_domain056','Promoter accounts and reward programmes',('growth','commissions','finance','partners_manage'),False,('partners',)),
    Board('partners_manage','Partner administration — manage','Financial','admin:accounts_referralpartner_changelist','Promoter accounts and reward programmes',('growth','commissions','finance','partners')),
    Board('growth','Growth & referral analytics','Executive','cw_owner_domain056','Recorded student and referral activity',('accounts','partners','referral','subscriptions','briefing'),False,('growth',)),
    Board('referral','Partner conversion analytics','Executive','partner_analytics','Per-partner tracked visits, registrations and payments',('growth','partners','commissions')),
    Board('accounts','Student accounts','Security & governance','cw_owner_domain056','Account management and complimentary access',('trust','subscriptions','support','growth','accounts_manage'),False,('accounts',)),
    Board('accounts_manage','Student accounts — manage','Security & governance','admin:accounts_studentuser_changelist','Account management and complimentary access',('trust','subscriptions','support','growth','accounts')),
    Board('trust','Campus Walk Trust','Security & governance','cw_owner_trust','Review trust and recovery cases',('accounts','devices','incidents','security','support'),True,trust=True),
    Board('devices','Trusted device inventory','Security & governance','cw_owner_domain056','Existing trusted device records',('trust','incidents','devices_manage'),True,('devices',)),
    Board('devices_manage','Trusted device inventory — manage','Security & governance','admin:cwic_trusteddevice_changelist','Existing trusted device records',('trust','incidents','devices'),True),
    Board('incidents','Security incident review','Security & governance','cw_owner_incidents','Review recorded security signals',('trust','operations','events','support'),True,mfa=True,trust=True),
    Board('security','Owner MFA','Security & governance','cw_owner_mfa','Manage owner authenticator',('trust','incidents','readiness'),True,(),True),
    Board('governance','Legal governance','Security & governance','cw_owner_governance','Privacy, feature switches and appeals',('notices','circles','trust','support','governance_health'),True),
    Board('support','Support Intelligence Centre','Security & governance','cw_owner_domain056','Review student support requests',('accounts','trust','governance','support_manage'),False,('support',)),
    Board('support_manage','Support tickets — manage','Security & governance','cw_owner_support_queue_r245','Review student support requests in the private owner queue',('accounts','trust','governance','support'),True,mfa=True),
    Board('knowledge','Knowledge & Daily Insights','Academic','cw_owner_domain056','Publisher feed freshness, educational notification content and reviewed briefs',('sources','academic','task_health','knowledge_review','operations'),True,('knowledge',)),
    Board('knowledge_review','Reviewed current affairs — manage','Academic','admin:cwic_dailyinsight056_changelist','Existing owner-reviewed briefs',('knowledge','sources','academic'),True),
    Board('admin','Advanced Django administration','Executive','admin:index','Detailed authorized management controls',('home','directory')),
)

def available(cwic, mfa, trust=False):
    return tuple(b for b in BOARDS if (cwic or not b.cwic) and (mfa or not b.mfa) and (trust or not b.trust))

def matches(board, query):
    return all(word in f'{board.title} {board.group} {board.description}'.casefold() for word in query.casefold().split())
