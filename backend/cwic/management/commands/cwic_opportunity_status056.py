"""Read-only Campus Opportunities commissioning and inventory status."""
import json
import os
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.db.models import Count
from datetime import timedelta
from cwic.models import Opportunity, OpportunityApplication, OpportunityEvidence, OpportunitySource, OperationRun
from cwic.autonomous_opportunities056 import policies
from cwic.career_visibility056 import visible
from cwic.opportunity_targets_m04 import TARGETS,families,STATES
from cwic.autonomous_source_rules056 import in_scope


class Command(BaseCommand):
    help = 'Report Campus Opportunities API, source permission, discovery and visible inventory status without changing data.'

    def add_arguments(self, parser):
        parser.add_argument('--require-ready', action='store_true', help='Exit with an error unless the existing CWIC API is enabled and at least one verified listing is visible.')

    def handle(self, *args, **options):
        now = timezone.now()
        try:
            policy_rows = [p for p in policies(now) if p.get('domain') == 'opportunities']
            policy_error = None
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            policy_rows = []
            policy_error = type(exc).__name__
        sources = OpportunitySource.objects.all()
        automatic = sources.filter(auto_managed=True)
        published = Opportunity.objects.filter(published=True)
        visible_qs = visible(now)
        visible_count = visible_qs.count()
        evidence = OpportunityEvidence.objects.all()
        grants_count = len(policy_rows)
        full_cwic = bool(getattr(settings, 'CWIC_CANDIDATE_ENABLED', False))
        api_enabled = full_cwic or bool(getattr(settings, 'CW_OPPORTUNITIES_ENABLED', False))
        directory_env_set = bool(os.environ.get('CW_CAREER_TRUSTED_DIRECTORIES', '').strip())
        result = {
            'checked_at': now.isoformat(),
            'api': {'enabled': api_enabled, 'mode': 'full_cwic' if full_cwic else 'opportunities_only' if api_enabled else 'disabled',
                    'trust_enabled': bool(getattr(settings, 'CW_TRUST_ENABLED', False)),
                    'auto_publish_enabled': os.environ.get('CW_OPPORTUNITY_AUTO_PUBLISH', '1') == '1'},
            'publisher_policy': {
                'configured_opportunity_grants': grants_count,
                'trusted_directories_env_set': directory_env_set,
                'configuration_error': policy_error,
                'publishers': [{'publisher': p['publisher'], 'host': p['host'], 'path_prefix': p['path_prefix'],
                                'expires_at': p['expiry'].isoformat(), 'seed_count': len(p['seeds'])} for p in policy_rows],
            },
            'sources': {
                'total': sources.count(),
                'approved': sources.filter(approved=True, owner_blocked=False).count(),
                'manual_approved': sources.filter(approved=True, auto_managed=False, owner_blocked=False).count(),
                'automatic_approved': automatic.filter(approved=True, owner_blocked=False, permission_expires__gt=now).count(),
                'qualification_backlog': automatic.filter(approved=False, owner_blocked=False).exclude(qualification_reason__startswith='Excluded automatically: ').count(),
                'auto_excluded_sources': automatic.filter(approved=False,owner_blocked=False,qualification_reason__startswith='Excluded automatically: ').count(),
                'total_unapproved_automatic': automatic.filter(approved=False,owner_blocked=False).count(),
                'permission_waiting': automatic.filter(approved=False,owner_blocked=False,qualification_due__isnull=True).count(),
                'qualification_due_now': automatic.filter(owner_blocked=False,qualification_due__lte=now).count(),
                'qualification_reasons': list(automatic.filter(approved=False,owner_blocked=False).order_by().values('qualification_reason').annotate(n=Count('pk')).order_by('-n','qualification_reason')[:20]),
                'owner_blocked': sources.filter(owner_blocked=True).count(),
                'discovered_feed_leads': sources.filter(approved=False).exclude(lead_origin='').count(),
                'search_permission_waiting': automatic.filter(approved=False,owner_blocked=False,qualification_due__isnull=True,lead_origin__in=['https://api.tavily.com/search','https://api.tech.ec.europa.eu/search-api/prod/rest/search']).count(),
                'approved_due': sources.filter(approved=True,owner_blocked=False,next_due__lte=now).count(),
                'failed_sources': sources.filter(failures__gt=0).count(),
                'successful_last_7d': sources.filter(last_success__gte=now-timedelta(days=7)).count(),
            },
            'inventory': {
                'all_candidate_records': Opportunity.objects.count(),
                'published_flag_records': published.count(),
                'currently_visible_verified_records': visible_count,
                'confirmed_evidence': evidence.filter(status='confirmed').count(),
                'review_evidence': evidence.filter(status='review').count(),
                'auto_excluded_evidence': evidence.filter(status='excluded').count(),
                'evidence_due_now': evidence.filter(next_due__lte=now).count(),
                'tracked_applications': OpportunityApplication.objects.count(),
                'target_visible_records': 1000,
                'shortfall_to_target': max(0, 1000 - visible_count),
                'visible_by_category': dict(visible_qs.order_by().values('category').annotate(n=Count('pk')).values_list('category','n')),
                'expired_evidence': evidence.filter(status='expired').count(),
                'review_reasons': list(evidence.filter(status__in=['review','excluded']).order_by().values('reason').annotate(n=Count('pk')).order_by('-n','reason')[:15]),
            },
        }
        digests=[p['digest'] for p in policy_rows]
        from django.db.models import Q
        actionable=evidence.filter(source__approved=True,source__owner_blocked=False,opportunity__owner_blocked_r137=False,next_due__lte=now).exclude(status='owner_blocked').filter(Q(source__auto_managed=False)|Q(source__permission_expires__gt=now,source__permission_digest__in=digests))
        from cwic.career_pipeline_m04 import CONFIGURED_FEED_ORIGIN,current_configured_feeds
        configured=~Q(source__lead_origin=CONFIGURED_FEED_ORIGIN)
        for url,hosts in current_configured_feeds().items():
            configured |= Q(source__lead_origin=CONFIGURED_FEED_ORIGIN,source__feed_url=url,source__allowed_hosts=hosts)
        actionable=actionable.filter(configured)
        result['inventory']['actionable_verification_due']=actionable.count()
        result['inventory']['fresh_actionable_due']=actionable.filter(content_sha256='').count()
        result['inventory']['blocked_or_not_current_due']=max(0,result['inventory']['evidence_due_now']-actionable.count())
        result['publisher_policy']['target_count']=len(TARGETS)
        result['target_coverage']=[{'family':family,'publisher':name,'url':url,'permission_matched':any(in_scope(url,p) for p in policy_rows),'registered':sources.filter(feed_url=url).exists(),'approved':sources.filter(feed_url=url,approved=True,owner_blocked=False).exists()} for family,name,url,_ in TARGETS]
        result['state_search_regions']=len(STATES)
        result['eu_api_enabled']=os.environ.get('CW_OPPORTUNITIES_EU_API','0')=='1'
        result['worker_evidence'] = list(OperationRun.objects.filter(task__in=['opportunity_eu_funding_discovery','career_broad_search_discovery','opportunity_discovery','opportunity_verification','opportunity_source_qualification','career_publisher_directory_discovery']).order_by('task').values('task','last_success','next_due','failures','summary'))
        if not api_enabled:
            result['readiness'] = 'cwic_api_disabled'
        elif policy_error:
            result['readiness'] = 'publisher_policy_configuration_error'
        elif grants_count == 0 and result['sources']['manual_approved'] == 0:
            result['readiness'] = 'no_authorized_publisher_sources'
        elif visible_count == 0:
            result['readiness'] = 'sources_or_verified_inventory_not_ready'
        else:
            result['readiness'] = 'live_verified_inventory_available'
        self.stdout.write(json.dumps(result, sort_keys=True, default=str))
        if options['require_ready'] and result['readiness'] != 'live_verified_inventory_available':
            raise CommandError('Campus Opportunities is not ready: ' + result['readiness'])
