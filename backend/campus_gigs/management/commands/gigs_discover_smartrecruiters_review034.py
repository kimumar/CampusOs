"""Review-only SmartRecruiters source collector. No publication/database mutation."""
import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from campus_gigs.discovery.smartrecruiters_approved034 import collect_approved

class Command(BaseCommand):
    help = "Discover approved SmartRecruiters boards; export review candidates, never publish"
    def add_arguments(self, parser):
        parser.add_argument("--config", required=True)
        parser.add_argument("--out", required=True)
    def handle(self, *args, **kwargs):
        try:
            config=json.loads(Path(kwargs["config"]).expanduser().read_text(encoding="utf-8"))
            result=collect_approved(config)
        except (OSError,ValueError,TypeError) as exc:
            raise CommandError("Source configuration invalid or unavailable") from exc
        target=Path(kwargs["out"]).expanduser().resolve()
        if target.exists():raise CommandError("Review output exists; refusing overwrite")
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        self.stdout.write("SmartRecruiters boards=%s; review candidates=%s; errors=%s; published=0" % (
            result["boards_checked"],len(result["candidates"]),len(result["errors"])))
