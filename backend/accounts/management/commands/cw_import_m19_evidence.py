"""Import only the allowlisted summary of a verified owner-local scanner run."""
import json,sys
from pathlib import Path
from zipfile import ZipFile
from django.core.management.base import BaseCommand,CommandError
from cwic.services import record_event

class Command(BaseCommand):
    help='Record exact private M19 scanner evidence summary; never grant installation or production authorization.'
    def add_arguments(self,parser):
        for name in ('package','archive','evidence','sha256'):parser.add_argument('--'+name,required=True)
    def handle(self,*args,**options):
        sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'scripts'))
        from m19_acceptance_r18 import validate,regular,sha
        from check_m01_package import check
        try:
            package=Path(options['package']).resolve(); archive=regular(options['archive']); evidence=Path(options['evidence']).absolute()
            if sha(archive)!=options['sha256']:raise ValueError('Archive fingerprint mismatch')
            check(package)
            with ZipFile(archive) as z:
                if z.read('PACKAGE_CONTENT_SHA256.json')!=(package/'PACKAGE_CONTENT_SHA256.json').read_bytes():raise ValueError('Package manifest differs from archive')
            files=validate(package,evidence,options['sha256'])
            report=json.loads(files[0].read_text())
            summary={'archive_sha256':options['sha256'],'candidate_manifest_sha256':report['binding']['candidate_manifest_sha256'],'git_head':report['git_head'],'report_sha256':sha(files[0]),'checks':sorted(x['step'] for x in report['steps']),'production_authorized':False,'isolated_synthetic':True}
            event=record_event(key='m19-scan:'+summary['report_sha256'],kind='engineering.m19_scanner_summary',payload=summary)
        except (ValueError,OSError,KeyError) as exc:raise CommandError('Scanner evidence rejected; review private inputs') from exc
        self.stdout.write(self.style.SUCCESS('Verified historical scan summary recorded: '+str(event.pk)))
