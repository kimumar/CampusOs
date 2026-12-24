from datetime import timedelta
from django.test import TestCase,override_settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from .models import DomainEvent,EventDelivery056,FeatureSwitch,University,Department,AcademicUnit,AcademicMembership
from .services import record_event
from .access056 import decisions,allowed
from .event_delivery056 import enroll,claim,process,drain,replay_dead

class Foundation056(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='foundation056@example.test',password='SyntheticOnly!056',email_verified=True,complimentary_lifetime=True)
    @override_settings(CWIC_CANDIDATE_ENABLED=True)
    def test_scoped_switch_consistency(self):
        owner=get_user_model().objects.create_superuser(email='owner056@example.test',password='SyntheticOnly!056')
        uni=University.objects.create(code='u056',name='Synthetic')
        dep=Department.objects.create(code='d056',name='Synthetic')
        unit=AcademicUnit.objects.create(university=uni,department=dep,faculty='Synthetic')
        AcademicMembership.objects.create(user=self.user,unit=unit,level='100',verified=True)
        FeatureSwitch.objects.create(feature='connect',university=uni,enabled=False,changed_by=owner)
        self.assertFalse(decisions(self.user)['features']['connect_integration'])
        self.assertFalse(allowed(self.user,'connect'))
        self.assertTrue(allowed(self.user,'gigs'))
        other=get_user_model().objects.create_user(email='other056@example.test',email_verified=True)
        self.assertTrue(allowed(other,'connect'))
        self.assertFalse(allowed(other,'opportunities'))
    def test_outbox_atomic_handler_and_replay(self):
        e=record_event(key='foundation:1',kind='test.foundation',payload={'id':1})
        self.assertEqual(enroll('test_consumer',('test.foundation',)),1)
        self.assertEqual(enroll('test_consumer',('test.foundation',)),0)
        def failing(event):
            record_event(key='foundation:effect',kind='test.effect',payload={'id':event.pk})
            raise RuntimeError('Never expose private error text')
        item=claim('test_consumer');self.assertEqual(process(item,failing),'pending')
        self.assertFalse(DomainEvent.objects.filter(key='foundation:effect').exists())
        row=EventDelivery056.objects.get(event=e);self.assertEqual(row.last_error,'RuntimeError')
        EventDelivery056.objects.filter(pk=row.pk).update(attempts=5,next_due=timezone.now()-timedelta(seconds=1))
        self.assertEqual(process(claim('test_consumer'),failing),'dead')
        self.assertTrue(replay_dead(row.pk,'test_consumer'))
        def success(event):record_event(key='foundation:effect',kind='test.effect',payload={'id':event.pk})
        self.assertEqual(drain('test_consumer',{'test.foundation':{1:success}})['done'],1)
        self.assertEqual(drain('test_consumer',{'test.foundation':{1:success}})['done'],0)
        self.assertFalse(replay_dead(row.pk,'test_consumer'))
        self.assertEqual(DomainEvent.objects.filter(key='foundation:effect').count(),1)
    def test_expired_claim_fenced(self):
        record_event(key='foundation:2',kind='test.foundation',payload={})
        enroll('test_consumer',('test.foundation',));old=claim('test_consumer')
        EventDelivery056.objects.filter(pk=old[0]).update(lease_until=timezone.now()-timedelta(seconds=1))
        new=claim('test_consumer');self.assertNotEqual(old,new)
        self.assertEqual(process(old,lambda e:self.fail('stale handler executed')),'stale')
        self.assertEqual(process(new,lambda e:None),'done')
    def test_unsupported_version_no_effect(self):
        record_event(key='foundation:3',kind='test.foundation',payload={},version=2)
        result=drain('test_consumer',{'test.foundation':{1:lambda e:self.fail('wrong contract')}})
        self.assertEqual(result['pending'],1)

    def test_consent_purpose_is_current_and_optional(self):
        from .models import PolicyDocument,OptionalConsent055n
        from .consent055n import purpose_allowed
        now=timezone.now();doc=PolicyDocument.objects.create(key='optional-example056',version=1,title='Synthetic',body='Test',published_at=now)
        self.assertFalse(purpose_allowed(self.user,doc.key))
        OptionalConsent055n.objects.create(user=self.user,document=doc,granted=True)
        self.assertTrue(purpose_allowed(self.user,doc.key))
        PolicyDocument.objects.create(key=doc.key,version=2,title='Synthetic',body='Updated',published_at=now)
        self.assertFalse(purpose_allowed(self.user,doc.key))
        self.assertFalse(purpose_allowed(self.user,'terms'))
