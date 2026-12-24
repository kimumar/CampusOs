"""Test invoice reconciliation only. Authenticated webhook is a signal;
fetch subscription and transaction before recording independent sandbox evidence.
"""
from django.conf import settings
from django.db import transaction
from .commerce_m01 import sandbox_allowed,paystack_mode
from .paystack_service import commerce_call,verify
from .paystack_renewal_rules_m01 import invoice_reference,verify_invoice
from .models import CommerceReceiptM01,CommerceRenewalM01


def reconcile_test_invoice(data):
    if paystack_mode()!='test':return False
    code,ref,_=invoice_reference(data,None)
    renewal=CommerceRenewalM01.objects.select_related('user','receipt').filter(provider_code=code,receipt__sandbox=True).first()
    if not renewal or not sandbox_allowed(renewal.user):return False
    # Provider network reads occur outside row locks; never creates or retries a debit.
    info=commerce_call('GET','/subscription/'+code)
    receipt=verify(ref)
    checked=verify_invoice(data,info,receipt,email=renewal.user.email,plan_code=settings.CW_PAYSTACK_MONTHLY_TEST_PLAN,expected_code=code,amount_kobo=renewal.plan_amount_kobo)
    with transaction.atomic():
        from .models import CampusBusinessSettings,StudentUser
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        fresh=StudentUser.objects.select_for_update().get(pk=renewal.user_id)
        current=CommerceRenewalM01.objects.select_for_update().get(pk=renewal.pk)
        if current.provider_code!=code or not current.receipt.sandbox or current.plan_amount_kobo!=renewal.plan_amount_kobo or current.user_id!=renewal.user_id:raise ValueError('Subscription binding changed')
        from .commerce_m01 import claim_paystack_identity
        from cwic.services import record_event
        if not sandbox_allowed(fresh) or fresh.email!=renewal.user.email:raise ValueError('Sandbox account changed')
        claim_paystack_identity(domain='test',provider_id=receipt.get('id'),reference=checked['reference'],amount_kobo=current.plan_amount_kobo,account=fresh.pk)
        record_event(key='paystack-test-invoice:'+checked['invoice'],kind='finance.paystack_test_invoice_identity_m45a',payload={'reference':checked['reference'],'renewal':current.pk,'amount_kobo':current.plan_amount_kobo,'end':checked['end'].isoformat()})
        row,_=CommerceReceiptM01.objects.get_or_create(provider='paystack',reference=checked['reference'],defaults={'user':renewal.user,'sandbox':True,'amount_kobo':current.plan_amount_kobo,'state':'verified_test_renewal','expires_at':checked['end']})
        if not row.sandbox or row.user_id!=renewal.user_id or row.amount_kobo!=current.plan_amount_kobo or row.state!='verified_test_renewal' or row.expires_at!=checked['end']:raise ValueError('Renewal receipt conflict')
    return True
