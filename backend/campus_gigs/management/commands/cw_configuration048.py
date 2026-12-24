"""Redacted configuration gate; does not modify the application or contact third parties."""
import json,os
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
class Command(BaseCommand):
    def add_arguments(self,p):p.add_argument('--production',action='store_true')
    def handle(self,*args,**opts):
        result={'settings':os.getenv('DJANGO_SETTINGS_MODULE',''),'database_vendor':connection.vendor,'debug':settings.DEBUG,'recruitment_enabled':os.getenv('CW_RECRUITMENT_ENABLED')=='1','configured_provider_keys':{k:bool(os.getenv(k)) for k in ('TAVILY_API_KEY','EXA_API_KEY','BREVO_API_KEY','PAYSTACK_SECRET_KEY','HIMALAYAS_API_KEY','CAREERJET_API_KEY')}}
        if opts['production']:
            from config.production_contract048 import validate
            try:validate(os.environ)
            except ValueError as e:raise CommandError(str(e)) from None
            if 'cw048_cache' not in connection.introspection.table_names():raise CommandError('Database cache table missing; run createcachetable')
            if connection.vendor!='postgresql' or settings.DEBUG or not settings.SECURE_SSL_REDIRECT:raise CommandError('Wrong production settings module')
        with connection.cursor() as c:c.execute('SELECT 1');c.fetchone()
        executor=MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):raise CommandError('Unapplied migrations; no automatic schema changes made')
        result['database_connection']='ok';result['migration_state']='current'
        self.stdout.write(json.dumps(result,indent=2))
