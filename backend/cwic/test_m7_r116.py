"""Native acceptance fixtures; no external services."""
from django.test import TestCase
from .models import DomainEvent,EventDelivery056
from .event_delivery056 import enroll

class QueueBackpressure(TestCase):
    def test_unenrolled_events_survive_full_queue(self):
        DomainEvent.objects.bulk_create([DomainEvent(key=f'm7:{n}',kind='m7.test',payload={}) for n in range(502)])
        events=list(DomainEvent.objects.filter(kind='m7.test').order_by('pk'))
        EventDelivery056.objects.bulk_create([EventDelivery056(event=e,consumer='m7') for e in events[:500]])
        self.assertEqual(enroll('m7',('m7.test',)),0)
        self.assertEqual(DomainEvent.objects.filter(kind='m7.test').count(),502)
        EventDelivery056.objects.filter(event=events[0],consumer='m7').update(status='done')
        self.assertEqual(enroll('m7',('m7.test',)),1)
        self.assertEqual(EventDelivery056.objects.filter(consumer='m7',status='pending').count(),500)
        self.assertFalse(EventDelivery056.objects.filter(event=events[-1],consumer='m7').exists())
