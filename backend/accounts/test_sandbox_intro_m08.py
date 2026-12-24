from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from .models import CommerceReceiptM01,GooglePurchaseM01,GoogleOrderM01
from .commercial_m01 import prior_paid,intro_eligible

@override_settings(CW_TRUST_ENABLED=False)
class SandboxIntroM08(TestCase):
    def test_sandbox_order_cannot_consume_intro_offer(self):
        user=get_user_model().objects.create_user(email='sandbox-intro@example.test',email_verified=True)
        receipt=CommerceReceiptM01.objects.create(provider='google',reference='synthetic-intro',user=user,sandbox=True)
        purchase=GooglePurchaseM01.objects.create(receipt=receipt,ciphertext='synthetic')
        now=timezone.now()
        GoogleOrderM01.objects.create(purchase=purchase,order_id='synthetic-order',amount_kobo=30000,state='PROCESSED',service_start=now,service_end=now+timedelta(days=30),event_at=now)
        self.assertFalse(prior_paid(user));self.assertTrue(intro_eligible(user))
        receipt.sandbox=False;receipt.save(update_fields=['sandbox']);self.assertTrue(prior_paid(user));self.assertFalse(intro_eligible(user))
