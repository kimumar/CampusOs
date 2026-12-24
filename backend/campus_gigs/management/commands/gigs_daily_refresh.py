from django.core.management import call_command
from django.core.management.base import BaseCommand
class Command(BaseCommand):
    help='Compatibility alias for the strict scheduled worker.'
    def handle(self,*args,**options):
        call_command('gigs_intelligence037',stdout=self.stdout)
