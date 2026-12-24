from django.db import transaction
from django.utils import timezone
from .models import JournalEntry,JournalLine,DomainEvent
from .policy import balanced_posting

@transaction.atomic
def post_journal(*,reference,occurred_at,description,lines):
    """Post a balanced, idempotent journal. Source-backed payment integration calls this service."""
    lines=[tuple(line) for line in lines]
    balanced_posting(lines)
    if any(len(account)>80 or d>2**63-1 or c>2**63-1 for account,d,c in lines):raise ValueError('Journal line exceeds storage bounds')
    lines=sorted(lines)
    if not reference or len(reference)>160 or len(description)>240 or timezone.is_naive(occurred_at): raise ValueError('Invalid journal metadata')
    # Serialize financial posting with period closure. Existing identical replays
    # remain valid after close; new historical entries need approved adjustments.
    from .models import FinanceClose
    lock,_=FinanceClose.objects.get_or_create(pk=1)
    lock=FinanceClose.objects.select_for_update().get(pk=lock.pk)
    if lock.closed_before and occurred_at<lock.closed_before and not JournalEntry.objects.filter(reference=reference).exists():raise ValueError('Accounting period closed; authorized current-period adjustment required')
    entry,created=JournalEntry.objects.get_or_create(reference=reference,defaults={'occurred_at':occurred_at,'description':description})
    if not created:
        existing=sorted(entry.lines.values_list('account','debit_kobo','credit_kobo'))
        if existing!=lines or entry.occurred_at!=occurred_at or entry.description!=description: raise ValueError('Journal idempotency conflict')
        return entry
    JournalLine.objects.bulk_create([JournalLine(entry=entry,account=a,debit_kobo=d,credit_kobo=c) for a,d,c in lines])
    return entry

@transaction.atomic
def record_event(*,key,kind,payload,version=1):
    """Caller must use the enclosing business transaction for atomic outbox creation."""
    event,created=DomainEvent.objects.get_or_create(key=key,defaults={'kind':kind,'payload':payload,'version':version})
    if not created and (event.kind,event.version,event.payload)!=(kind,version,payload): raise ValueError('Event idempotency conflict')
    return event
