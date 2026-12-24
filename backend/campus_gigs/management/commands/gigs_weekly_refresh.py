from django.core.management import call_command
from django.core.management.base import BaseCommand
class Command(BaseCommand):
    help='Compatibility alias for strict refresh and audit.'
    def add_arguments(self,p):p.add_argument('--target',type=int,default=1500);p.add_argument('--skip-network',action='store_true')
    def handle(self,*args,**options):
        if not 1000<=options['target']<=10000:raise ValueError('Invalid target')
        call_command('gigs_intelligence037',audit=options['skip_network'],force=not options['skip_network'],stdout=self.stdout)
