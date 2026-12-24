import json
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from cwic.models import GovernanceRequest
from cwic.retention_inventory_m08 import inventory

class Command(BaseCommand):
    help='Read-only private operator inventory for a pending deletion request. Never erases or anonymizes records.'
    def add_arguments(self,parser):parser.add_argument('request_id',type=int)
    def handle(self,*args,**opts):
        request=GovernanceRequest.objects.filter(pk=opts['request_id'],kind='account_deletion',status='pending').first()
        if not request:raise CommandError('Pending deletion request required')
        self.stdout.write(json.dumps(inventory(get_user_model().objects.get(pk=request.user_id)),sort_keys=True))
