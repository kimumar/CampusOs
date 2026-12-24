from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from accounts.worker_run056y import checkpoint
from cwic.models import OpportunitySource
from django.utils import timezone

class Command(BaseCommand):
    help='Register owner-configured official JSON feeds for the existing bounded discovery/verification workers; dry run validates configuration only.'
    def add_arguments(self,p):p.add_argument('--apply',action='store_true')
    @guarded_cycle_command
    def handle(self,*args,**options):
        from cwic.career_pipeline_m04 import configured_feeds,CONFIGURED_FEED_ORIGIN
        try:configs=configured_feeds()
        except ValueError as e:raise CommandError('Invalid approved source configuration') from e
        totals={'sources':len(configs),'scheduled':0,'existing':0,'blocked_or_conflicting':0,'failed':0}
        if options['apply']:
            now=timezone.now()
            for url,hosts in configs.items():
                checkpoint()
                with transaction.atomic():
                    # Configuration is explicit owner approval for NEW manual feeds.
                    # Never convert an existing autonomous/blocked/unapproved source.
                    source,created=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':('Configured official feed: '+url)[:160],'allowed_hosts':hosts,'lead_origin':CONFIGURED_FEED_ORIGIN,'feed_format':'json','approved':True,'auto_managed':False,'next_due':now})
                    if created:totals['scheduled']+=1
                    elif source.owner_blocked or not source.approved or source.auto_managed or source.feed_format!='json' or set(source.allowed_hosts)!=set(hosts):totals['blocked_or_conflicting']+=1
                    else:totals['existing']+=1
        self.stdout.write(json.dumps(totals,sort_keys=True))
