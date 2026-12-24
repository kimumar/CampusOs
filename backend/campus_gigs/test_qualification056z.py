"""Synthetic database qualification cases. Never contact real providers."""
from datetime import timedelta
from unittest.mock import patch
from django.db import OperationalError
from django.test import TestCase
from django.utils import timezone
from .models import JobSource, SourceEvidence037
from .autonomy042 import auto_approve_public_sources
from .safety036 import FetchError
from accounts.worker_run056y import WorkerStop

class Qualification056Z(TestCase):
    def source(self,name,approved=False,details=None):
        now=timezone.now()
        s=JobSource.objects.create(name=name,base_url='https://jobs.lever.co/'+name,access_method='lever',enabled=approved,distribution_permitted=approved,terms_checked_at=now if approved else None)
        ev=SourceEvidence037.objects.create(source=s,status='connected' if approved else 'discovered',permission_expires=now+timedelta(days=3) if approved else None,details=details if details is not None else {})
        return s,ev

    def qualify(self,probe,**kw):
        with patch('campus_gigs.autonomous_feeds056.qualify',return_value={'approved':0}),patch('campus_gigs.autonomy042._auto_approve_one',side_effect=probe):
            return auto_approve_public_sources(**kw)

    def test_provider_failure_does_not_abort_next_source(self):
        s,ev=self.source('first',True,{'auto_approval_failures':'bad-old-value'});other,_=self.source('second')
        seen=[]
        def probe(source,*args):
            seen.append(source.pk)
            if source.pk==s.pk:raise FetchError('Transient provider failure')
            return 'approved',2,1
        out=self.qualify(probe,batch=5,seconds=300)
        self.assertEqual(seen,[s.pk,other.pk]);self.assertEqual(out['failed'],1);self.assertEqual(out['approved'],1)
        s.refresh_from_db();ev.refresh_from_db();self.assertTrue(s.enabled);self.assertTrue(s.distribution_permitted);self.assertEqual(ev.details['auto_approval_failures'],1)
    def test_explicit_denial_disables(self):
        s,ev=self.source('denied',True)
        def probe(*args):raise FetchError('HTTP 403')
        self.qualify(probe);s.refresh_from_db();self.assertFalse(s.distribution_permitted)
    def test_database_failure_not_recorded_as_publisher_failure(self):
        s,ev=self.source('busy',True)
        def probe(*args):raise OperationalError('database is locked')
        with self.assertRaises(OperationalError):self.qualify(probe)
        s.refresh_from_db();ev.refresh_from_db();self.assertTrue(s.enabled);self.assertEqual(ev.status,'connected')
    def test_owner_stop_not_recorded_as_publisher_failure(self):
        s,ev=self.source('stop',True)
        def probe(*args):raise WorkerStop('stop')
        with self.assertRaises(WorkerStop):self.qualify(probe)
        ev.refresh_from_db();self.assertEqual(ev.status,'connected')
    def test_budget_defers_without_disabling_other_sources(self):
        a,_=self.source('one');b,_=self.source('two',True)
        out=self.qualify(lambda *args:('approved',0,1),batch=1,seconds=300)
        self.assertEqual(out['attempted'],1);self.assertEqual(out['deferred_scan'],1);b.refresh_from_db();self.assertTrue(b.enabled)
    def test_owner_change_fences_failed_probe(self):
        s,ev=self.source('fenced',True)
        def probe(*args):
            SourceEvidence037.objects.filter(pk=ev.pk).update(status='disabled',details={'owner_disabled':True})
            raise FetchError('HTTP 403')
        out=self.qualify(probe);ev.refresh_from_db();self.assertEqual(ev.status,'disabled');self.assertTrue(ev.details['owner_disabled']);self.assertEqual(out['changed_during_probe'],1)
