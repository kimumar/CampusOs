from django.core.management.base import BaseCommand,CommandError
from campus_gigs.models import JobOpportunity
from campus_gigs.duplicate_rules055l import review_groups
import json
class Command(BaseCommand):
    help='Bounded cross-source duplicate proposals; never merge or delete jobs.'
    def add_arguments(self,p):p.add_argument('--limit',type=int,default=10000)
    def handle(self,*args,**options):
        limit=options['limit']
        if not 1<=limit<=20000:raise CommandError('Limit must be 1–20000')
        rows=JobOpportunity.objects.filter(active=True,reported_closed=False).order_by('pk').values('pk','source_id','application_url','employer','title','arrangement','state','city')[:limit].iterator(chunk_size=500)
        data=review_groups(rows);data['inventory_limit']=limit;data['inventory_may_be_truncated']=data['examined']==limit
        self.stdout.write(json.dumps(data))
