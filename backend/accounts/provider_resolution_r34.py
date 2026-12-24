"""Owner-authorized recovery of unknown operations without a repeat provider write."""
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent
from cwic.services import record_event
from cwic.finance055k import source_evidence
from .business_m09 import owner
from .models import CampusBusinessSettings, PaystackRenewalInvoiceM01, BusinessPolicyM09


@transaction.atomic
def requeue_invoice(actor,pk,evidence,reason):
    owner(actor);source_evidence(evidence)
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Evidence review reason required')
    invoice=PaystackRenewalInvoiceM01.objects.select_for_update().get(pk=pk,renewal__receipt__sandbox=False)
    if invoice.state!='review' or invoice.payment_id is not None:raise ValueError('Only unposted reviewed invoice may be retried')
    # Exact replay of the same authorization does not reset attempts again.
    key=f'm10-invoice-retry:{invoice.pk}:{evidence}'
    if DomainEvent.objects.filter(key=key).exists():raise ValueError('Retry evidence already used; fresh review required')
    record_event(key=key,kind='business.paystack_invoice_retry_r34',payload={'invoice':invoice.pk,'actor':str(actor.pk),'evidence':evidence,'reason':reason.strip(),'previous_attempts':invoice.attempts,'money_moved':False})
    invoice.state='pending';invoice.attempts=0;invoice.due_at=timezone.now()
    invoice.save(update_fields=['state','attempts','due_at','updated_at'])
    return invoice


@transaction.atomic
def retire_unknown_google_migration(actor,policy_id,evidence,reason):
    """Retire the old request without asserting it succeeded or retrying it.

    The owner reviews the provider console and uploads supporting evidence.
    Each subscriber's actual charge still requires independently applied price
    evidence. The original durable intent remains permanently non-repeatable.
    """
    owner(actor);source_evidence(evidence)
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Evidence review reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    BusinessPolicyM09.objects.get(pk=policy_id)
    key=f'm10-google-legacy-migration:{policy_id}'
    intent=DomainEvent.objects.filter(key=key,kind='business.google_legacy_migration_intent_r28').first()
    if not intent or DomainEvent.objects.filter(key=key+':requested').exists():raise ValueError('No unknown migration intent to retire')
    return record_event(key=key+':retired',kind='business.google_legacy_migration_retired_r34',payload={'policy':policy_id,'intent':intent.pk,'actor':str(actor.pk),'evidence':evidence,'reason':reason.strip(),'provider_outcome':'unknown','consent_verified':False,'money_moved':False})
