from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
from django.core.management.base import BaseCommand
from django.utils import timezone
from campus_gigs.models import JobOpportunity, MaintenanceRun


class Command(BaseCommand):
    help = "Safely archive jobs with explicitly passed deadlines; no scraping or external requests."

    @guarded_command
    def handle(self, *args, **kwargs):
        now=timezone.now()
        with fenced_atomic():
            run=MaintenanceRun.objects.create(task="expiry")
            due=JobOpportunity.objects.filter(active=True,deadline__lt=now)
            ids=list(due.order_by('pk').values_list('pk',flat=True)[:1000])
            count=due.filter(pk__in=ids).update(active=False)
            run.status='partial' if due.exists() else 'success'
            run.finished_at=timezone.now()
            run.details={'expired_archived':count,'more_due':run.status=='partial'}
            run.save(update_fields=['status','finished_at','details'])
        self.stdout.write(self.style.SUCCESS(f"Archived {count} expired jobs; more due: {run.status=='partial'}"))
