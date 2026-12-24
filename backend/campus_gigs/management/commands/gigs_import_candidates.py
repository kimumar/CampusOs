from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from campus_gigs.models import JobCandidate, JobSource, MaintenanceRun
from django.utils import timezone
class Command(BaseCommand):
    help="Import weekly discovery artifact into a NON-PUBLIC owner-review queue."
    def add_arguments(self, parser): parser.add_argument("candidate_file")
    @guarded_command
    def handle(self,*args,**options):
        with Path(options["candidate_file"]).open("rb") as stream:
            raw=stream.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:raise CommandError("Artifact too large")
        obj=json.loads(raw)
        if not isinstance(obj.get("candidates"),list): raise CommandError("Invalid artifact")
        count=0
        for item in obj["candidates"][:5000]:
            with fenced_atomic():
                source=JobSource.objects.filter(name=item.get("source"),enabled=True,distribution_permitted=True).first()
                if not source: continue
                if not item.get("review_required",True): continue
                if not str(item.get("application_url","")).startswith("https://"): continue
                JobCandidate.objects.update_or_create(source_name=source.name,source_id=str(item["source_id"])[:160],defaults={
                    "title":str(item["title"])[:240],"employer":str(item["employer"])[:200],
                    "location":str(item.get("location",""))[:160],"description":str(item.get("description",""))[:5000],
                    "application_url":str(item["application_url"])[:1200],"review_status":"pending"})
                count+=1
        with fenced_atomic():
            MaintenanceRun.objects.create(task="candidate_import",status="success",finished_at=timezone.now(),details={"processed":count})
        self.stdout.write(self.style.SUCCESS(f"{count} candidates queued for owner review; none auto-published"))
