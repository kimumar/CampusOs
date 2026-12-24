"""Synthetic SQLite-to-PostgreSQL transfer acceptance for CI only.
No source database supplied; creates fresh synthetic fixture in temporary storage.
Destination must be a disposable loopback database created by the CI service.
"""
import json
import os
from pathlib import Path
import tempfile
from postgres_transfer_m08 import transfer, validate_destination
from rehearse_m01_migration import configure


def main():
    url=os.environ.get('CW_REHEARSAL_POSTGRES_URL','')
    name=validate_destination(url)
    if name!='cw_rehearsal_ci_fixture' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise ValueError('Synthetic GitHub Actions database required')
    with tempfile.TemporaryDirectory(prefix='cw-transfer-ci-') as tmp:
        root=Path(tmp); configure(root/'synthetic.sqlite3',root)
        import django,dj_database_url
        from django.conf import settings
        settings.DATABASES['cw_rehearsal']=dj_database_url.parse(url,conn_max_age=0)
        django.setup()
        from django.db import connections
        from django.core.management import call_command
        from django.contrib.auth import get_user_model
        try:
            source,target=connections['default'],connections['cw_rehearsal']
            if target.introspection.table_names():raise ValueError('CI destination must have no tables')
            for alias in ('default','cw_rehearsal'):
                call_command('migrate',database=alias,interactive=False,verbosity=0)
            U=get_user_model()
            user=U.objects.db_manager('default').create_user(email='transfer-fixture@example.test',email_verified=True)
            from accounts.models import AcademicRecord
            from django.utils import timezone
            original=AcademicRecord.objects.using('default').create(user=user,kind='course',record_id='fixture',payload={'name':'Synthetic course'},modified_at=timezone.now())
            result=transfer(source,target)
            imported=U.objects.using('cw_rehearsal').get(pk=user.pk)
            if imported.email!=user.email or not imported.email_verified:raise ValueError('Synthetic account changed')
            next_user=U.objects.db_manager('cw_rehearsal').create_user(email='transfer-next@example.test',email_verified=True)
            copied=AcademicRecord.objects.using('cw_rehearsal').get(pk=original.pk)
            if copied.payload!=original.payload or copied.user_id!=user.pk:raise ValueError('Synthetic academic record changed')
            next_record=AcademicRecord.objects.using('cw_rehearsal').create(user=next_user,kind='course',record_id='next-fixture',payload={},modified_at=timezone.now())
            if next_record.pk<=copied.pk:raise ValueError('Sequence did not advance')
            try:transfer(source,target)
            except ValueError as exc:
                if 'Destination contains application data' not in str(exc):raise
            else:raise ValueError('Transfer incorrectly accepted populated database')
            if U.objects.using('cw_rehearsal').count()!=2:raise ValueError('Rejected replay changed data')
            print(json.dumps({'tables':result['tables'],'rows':result['rows'],'synthetic_transfer_passed':True,'sequence_passed':True,'populated_target_rejected':True,'production_authorized':False},sort_keys=True))
        finally:connections.close_all()

if __name__=='__main__':main()
