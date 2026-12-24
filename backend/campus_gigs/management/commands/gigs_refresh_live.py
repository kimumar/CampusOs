"""Index minimal public job facts from official ATS posts; never copy employer descriptions."""
import json
from pathlib import Path
from urllib.parse import quote, urlparse
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from campus_gigs.discovery.collector import collect
from campus_gigs.models import JobCandidate, JobSource, JobOpportunity, CareerCategory, MaintenanceRun
from campus_gigs.auto_rules import evaluate, BLOCKED_MONIEPOINT_TITLES

CONFIG = Path(__file__).resolve().parents[2] / 'discovery' / 'sources.json'


class Command(BaseCommand):
    help = 'Discover, automatically screen and publish only independently eligible authorized jobs.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Read live feeds without database changes')
        parser.add_argument('--config', type=str, default=str(CONFIG))

    def handle(self, *args, **opts):
        if not opts.get('dry_run'):
            from django.core.management import call_command
            call_command('gigs_intelligence037',force=True,stdout=self.stdout)
            return
        path = Path(opts['config']).resolve()
        try:
            config = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise CommandError(f'Cannot read job source configuration: {exc}') from exc
        sources = config.get('sources', [])
        if not isinstance(sources, list) or not sources:
            raise CommandError('No configured discovery sources. Nothing was changed.')
        approved = {s['name']: s for s in sources if isinstance(s, dict) and s.get('approved_for_discovery') and s.get('name')}
        if not approved:
            raise CommandError('No discovery-approved sources. Nothing was changed.')

        result = collect(config)
        candidates = result['candidates']
        self.stdout.write(f"Boards checked: {result['boards_checked']}; candidates: {len(candidates)}; source errors: {len(result['errors'])}")
        for error in result['errors']:
            self.stderr.write(f"Source error [{error['source']}]: {error['reason']}")
        if opts['dry_run']:
            reasons = Counter()
            outcomes = Counter()
            for item in candidates:
                source = approved.get(item.get('source'), {})
                decision, reason, _ = evaluate({**item, 'description': item.get('_screening_description','')},
                                               reuse_permitted=bool(source.get('approved_for_link_index', False)))
                reasons[reason] += 1
                outcomes[decision] += 1
            self.stdout.write('DRY RUN: no database changes, no jobs published.')
            self.stdout.write(f"SCREENING: eligible={outcomes['eligible']} held={outcomes['hold']} rejected={outcomes['reject']}")
            for reason, count in reasons.most_common():
                self.stdout.write(f'  {reason}: {count}')
            return

        saved = 0
        published = 0
        held = 0
        rejected = 0
        reasons = Counter()
        now = timezone.now()
        with transaction.atomic():
            # Owner-explicit blocklist: deactivate existing published records immediately,
            # including those absent from the latest upstream feed.
            from django.db.models import Q
            exclusions = Q()
            for blocked_title in BLOCKED_MONIEPOINT_TITLES:
                exclusions |= Q(title__iexact=blocked_title)
            blocked_count = JobOpportunity.objects.filter(employer__iexact='Moniepoint', active=True).filter(exclusions).update(active=False)
            self.stdout.write(f'Owner-blocked active Moniepoint jobs deactivated: {blocked_count}')
            for name, source in approved.items():
                provider, board = source.get('provider', ''), source.get('board', '')
                # Source distribution flag stays false: employer descriptions are not reproduced.
                base = ('https://boards.greenhouse.io/' if provider == 'greenhouse' else 'https://jobs.lever.co/') + quote(str(board))
                db_source, _ = JobSource.objects.get_or_create(name=name, defaults={
                    'base_url': base, 'access_method': provider, 'enabled': True,
                    'distribution_permitted': False,
                })
                # Do not confer redistributable rights based solely on the source configuration.
                if not db_source.enabled:
                    continue
                for item in (i for i in candidates if i.get('source') == name):
                    source_id = str(item.get('source_id', ''))[:160]
                    application_url = str(item.get('application_url', ''))[:1200]
                    if not source_id or not application_url.startswith('https://'):
                        continue
                    # Link-only factual indexing is distinct from permission to redistribute descriptions.
                    # Restrict indexing to official supported ATS APIs and HTTPS employer job pages.
                    parsed = urlparse(application_url)
                    official_link = (parsed.scheme == 'https' and parsed.hostname is not None and (
                        (provider == 'greenhouse' and (parsed.hostname == 'greenhouse.io' or parsed.hostname.endswith('.greenhouse.io') or parsed.hostname == 'greenhouse.com' or parsed.hostname.endswith('.greenhouse.com'))) or
                        (provider == 'lever' and parsed.hostname == 'jobs.lever.co')
                    ))
                    link_index_allowed = bool(source.get('approved_for_link_index')) and provider in {'greenhouse','lever'} and official_link
                    decision, reason, meta = evaluate({**item, 'description':item.get('_screening_description','')}, reuse_permitted=link_index_allowed)
                    reasons[reason] += 1
                    if decision == 'reject':
                        rejected += 1
                        JobOpportunity.objects.filter(source=db_source, external_job_id=source_id).update(active=False)
                        continue
                    if decision == 'eligible' and meta.get('pay_status') == 'paid':
                        defaults = {
                            'title':str(item.get('title',''))[:240], 'employer':str(item.get('employer',''))[:200],
                            'description':'', 'arrangement':meta['arrangement'], 'state':meta['state'],
                            'compensation': {'paid':'Paid — amount not necessarily disclosed','unpaid':'Unpaid','unconfirmed':'Payment not confirmed'}[meta['pay_status']],
                            'nigeria_eligible':True, 'paid_confirmed':(meta['pay_status']=='paid'), 'undergraduate_eligible':True,
                            'application_url':application_url, 'source_evidence':'Public factual job index from official ATS listing; original employer page is authoritative; no description reproduced.',
                            'last_verified':now, 'published_at':now, 'active':True,
                        }
                        job, _ = JobOpportunity.objects.update_or_create(source=db_source, external_job_id=source_id, defaults=defaults)
                        tags=[]
                        for slug in meta['categories']:
                            tag,_ = CareerCategory.objects.get_or_create(slug=slug,defaults={'name':slug.replace('-',' ').title()})
                            tags.append(tag)
                        job.categories.set(tags)
                        # Prune the raw candidate after publication; only minimal public metadata remains.
                        JobCandidate.objects.filter(source_name=name,source_id=source_id).delete()
                        published += 1
                        continue
                    # An uncertain job must never remain published under stale verification.
                    JobOpportunity.objects.filter(source=db_source, external_job_id=source_id).update(active=False)
                    # Undetermined evidence: store minimal metadata only, never full descriptions or CVs.
                    defaults = {
                        'title':str(item.get('title',''))[:240], 'employer':str(item.get('employer',''))[:200],
                        'location':str(item.get('location',''))[:160], 'description':'',
                        'application_url':application_url,
                    }
                    candidate, created = JobCandidate.objects.get_or_create(
                        source_name=name, source_id=source_id,
                        defaults={**defaults, 'review_status':'pending'},
                    )
                    if not created and candidate.review_status == 'pending':
                        for field, value in defaults.items(): setattr(candidate, field, value)
                        candidate.save(update_fields=list(defaults))
                    held += 1
                    saved += 1
                if not any(e['source'] == name for e in result['errors']):
                    db_source.last_success = now
                    db_source.last_error = ''
                    db_source.save(update_fields=['last_success', 'last_error'])
                else:
                    db_source.last_error = '; '.join(e['reason'] for e in result['errors'] if e['source'] == name)[:2000]
                    db_source.save(update_fields=['last_error'])
            # Bounded storage for queue, listing index, and logs.
            from datetime import timedelta
            # Preserve review history and inventory; do not enforce arbitrary destructive caps.
            JobOpportunity.objects.filter(last_verified__lt=now-timedelta(days=60)).update(active=False)
            # Execution and financial receipts are never pruned by recruitment.
            # Retention policy and reviewed archival belong to M7/M30.
            MaintenanceRun.objects.create(task='jobs_publish', status='partial' if result['errors'] else 'success',
                finished_at=now, details={'candidates_seen': len(candidates), 'queued': saved, 'auto_published':published, 'held':held, 'rejected':rejected,
                                           'boards_checked': result['boards_checked'], 'errors': result['errors'], 'reason_counts':dict(reasons)})
        self.stdout.write(self.style.SUCCESS(f'Published {published}; held {held}; rejected {rejected}. No applicant records stored.'))
        for reason, count in reasons.most_common():
            self.stdout.write(f'  {reason}: {count}')
        if result['errors']:
            self.stdout.write(self.style.WARNING('Some sources failed; inspect source errors in Django admin.'))
