"""Export/check or explicitly replay local access suppression on a restored copy.
Never silently erase financial/shared records or certify a restored service.
Retain the independent ledger encrypted outside the backup generation.
"""
import json
import os
from pathlib import Path
from uuid import UUID
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from cwic.models import DomainEvent, TrustedSession, TrustedDevice, PushEndpoint, DeviceRecovery
from cwic.deletion_restore_rules_r43 import parse_ledger, MAX_LEDGER_BYTES


def chunks(ids):
    ids=sorted(ids)
    for offset in range(0,len(ids),400):yield ids[offset:offset+400]


def export_data():
    accounts=set();restricted=set();unknown=0
    kinds=('governance.account.private_erased','governance.account.deletion_restricted','governance.account.restore_suppressed')
    for kind,payload in DomainEvent.objects.filter(kind__in=kinds).values_list('kind','payload').iterator():
        try:
            erased=kind=='governance.account.private_erased' or (kind=='governance.account.restore_suppressed' and payload['disposition']=='erased')
            (accounts if erased else restricted).add(str(UUID(payload['account_uuid'])))
        except (ValueError,TypeError,KeyError):unknown+=1
    return {'schema':2,'accounts':sorted(accounts),'restricted_accounts':sorted(restricted-accounts),'unmapped_historical_events':unknown}


@transaction.atomic
def suppress_restored(erased,restricted,digest):
    """Only call against a verified, offline restore target. Do not delete rows."""
    from cwic.account_deletion_m08 import restrict_locked_account
    from cwic.services import record_event
    User=get_user_model()
    # A conflicting local disposition or privileged account aborts the entire replay.
    current=export_data()
    if current['unmapped_historical_events']:
        raise ValueError('Unmapped local deletion evidence requires review')
    if set(current['accounts'])-erased or set(current['restricted_accounts'])-(erased|restricted):
        raise ValueError('Independent ledger is older than local deletion evidence')
    for group in chunks(erased|restricted):
        users=list(User.objects.select_for_update().filter(pk__in=group).order_by('pk'))
        for user in users:restrict_locked_account(user)
        for account in group:
            disposition='erased' if account in erased else 'restricted'
            key=f'governance:restore-suppressed:{disposition}:{account}'
            event=DomainEvent.objects.filter(key=key).first()
            if event:
                if event.kind!='governance.account.restore_suppressed' or event.payload.get('account_uuid')!=account or event.payload.get('disposition')!=disposition:
                    raise ValueError('Restore disposition evidence conflict')
            else:
                record_event(key=key,kind='governance.account.restore_suppressed',payload={'account_uuid':account,'disposition':disposition,'ledger_sha256':digest})


def check_restored(erased,restricted,unknown):
    User=get_user_model();present=active=usable=unrevoked=push=recovery=0
    for group in chunks(erased):present+=User.objects.filter(pk__in=group).count()
    for group in chunks(restricted):
        users=User.objects.filter(pk__in=group)
        active+=users.filter(is_active=True).count()
        usable+=sum(user.has_usable_password() for user in users.only('password').iterator())
        unrevoked+=TrustedSession.objects.filter(user_id__in=group,revoked_at__isnull=True).count()+TrustedDevice.objects.filter(user_id__in=group,revoked_at__isnull=True).count()
        push+=PushEndpoint.objects.filter(session__user_id__in=group,active=True).count()
        recovery+=DeviceRecovery.objects.filter(user_id__in=group).count()
    local=export_data()
    stale=len(set(local['accounts'])-erased)+len(set(local['restricted_accounts'])-(erased|restricted))
    return {'resurrected_accounts':present,'reactivated_restricted_accounts':active,'usable_restricted_passwords':usable,'unrevoked_restricted_credentials':unrevoked,'active_restricted_push_endpoints':push,'pending_restricted_recovery':recovery,'unmapped_historical_events':unknown+local['unmapped_historical_events'],'missing_local_dispositions':stale,'restore_exposure_allowed':False}


class Command(BaseCommand):
    help='Private deletion restore check/replay; replay requires the independently pinned ledger and explicit offline-target assertion.'
    def add_arguments(self,parser):
        parser.add_argument('mode',choices=('export','check','replay'))
        parser.add_argument('ledger',type=Path)
        parser.add_argument('--expected-sha256')
        parser.add_argument('--offline-restore-target',action='store_true')
    def handle(self,*args,**opts):
        path=opts['ledger'];mode=opts['mode']
        if mode=='export':
            row=export_data()
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(row,f,sort_keys=True);f.flush();os.fsync(f.fileno())
            self.stdout.write(json.dumps({'count':len(row['accounts']),'restricted_count':len(row['restricted_accounts']),'unmapped_historical_events':row['unmapped_historical_events'],'private_ledger_written':True}))
            return
        try:
            if path.is_symlink() or not path.is_file():raise ValueError('Private ledger required')
            with path.open('rb') as f:raw=f.read(MAX_LEDGER_BYTES+1)
            erased,restricted,unknown,digest=parse_ledger(raw,opts.get('expected_sha256'))
            if mode=='replay':
                if not opts.get('offline_restore_target') or not opts.get('expected_sha256') or unknown:
                    raise ValueError('Pinned, mapped ledger and explicit offline restore target required')
                # Suppression commits even when a resurrected erased row still
                # blocks the following check. Retained records are never destroyed.
                suppress_restored(erased,restricted,digest)
            report=check_restored(erased,restricted,unknown)
        except (ValueError,TypeError,OSError) as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(report))
        if any(v for k,v in report.items() if k!='restore_exposure_allowed'):
            raise CommandError('Deletion review blocks restored service exposure')
