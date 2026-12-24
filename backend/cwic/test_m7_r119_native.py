from django.test import TransactionTestCase
from .models import DomainEvent,EventDelivery056,ResourceAdmissionR119
from .event_delivery056 import enroll,replay_dead
from .resource_admission_r119 import reserve_response
from .resource_admission_rules_r119 import HOURLY_BYTES
class ResourceGateR119(TransactionTestCase):
    def test_queue_never_grows_past_limit(self):
        consumer='test-r119';events=DomainEvent.objects.bulk_create([DomainEvent(key=f'test-r119-{n}',kind='test.r119',payload={}) for n in range(502)])
        EventDelivery056.objects.bulk_create([EventDelivery056(event=e,consumer=consumer) for e in events[:499]])
        dead=EventDelivery056.objects.create(event=events[499],consumer=consumer,status='dead')
        self.assertEqual(enroll(consumer,['test.r119'],50),1)
        self.assertFalse(replay_dead(dead.pk,consumer))
        self.assertEqual(EventDelivery056.objects.filter(consumer=consumer,status__in=('pending','running')).count(),500)
        self.assertEqual(DomainEvent.objects.filter(kind='test.r119').count(),502)
    def test_committed_bytes_and_denial(self):
        reserve_response(HOURLY_BYTES)
        with self.assertRaises(ValueError):reserve_response(1)
        self.assertEqual(ResourceAdmissionR119.objects.get(pk='optional-response-bytes').reserved_bytes,HOURLY_BYTES)
