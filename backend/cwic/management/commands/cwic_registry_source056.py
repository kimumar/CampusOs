from cwic.worker_lock_m07 import guarded_cycle_command
"""Retrieve a configured canonical curriculum feed, preview then explicitly apply exact digest."""
import json, os, csv, hashlib
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from cwic.registry_rules055n import reviewed_rows
from cwic.registry055n import apply_registry
from cwic.shared_source055n import retrieve
from cwic.source_cache_rules056 import scope_key
from cwic.curriculum_csv056 import canonical_curriculum
from cwic.curriculum_html056 import canonical_html
from cwic.curriculum_pdf056 import canonical_pdf

class Command(BaseCommand):
    help='Preview approved canonical curriculum feed; no writes without exact reviewed digest.'
    def add_arguments(self,p):
        p.add_argument('--apply-digest')
        p.add_argument('--local-approved-pdf', help='Operator-approved local PDF; explicit six-column tables only')
        p.add_argument('--source-digest', help='Required with PDF apply; SHA256 of the reviewed original PDF')
    @guarded_cycle_command
    def handle(self,*args,**options):
        url=os.environ.get('CW_REGISTRY_SOURCE_URL','')
        hosts={h.strip().lower() for h in os.environ.get('CW_REGISTRY_SOURCE_HOSTS','').split(',') if h.strip()}
        local=options.get('local_approved_pdf')
        if not local and (not url or not hosts):raise CommandError('Configure approved curriculum URL and exact host allowlist.')
        try:
            kind=os.environ.get('CW_REGISTRY_SOURCE_FORMAT','json')
            if kind not in ('json','csv','html'):raise ValueError('Unsupported registry source format')
            code=os.environ.get('CW_REGISTRY_UNIVERSITY_CODE','');name=os.environ.get('CW_REGISTRY_UNIVERSITY_NAME','')
            if local:
                with Path(local).open('rb') as stream:received=stream.read(1048577)
                if options['apply_digest'] and options.get('source_digest')!=hashlib.sha256(received).hexdigest():raise ValueError('Original PDF fingerprint changed or absent')
                raw=canonical_pdf(received,code,name,os.environ.get('CW_REGISTRY_PDFTOTEXT',''))
            else:
                received=retrieve(url,hosts,'page' if kind=='html' else kind,fresh=True,scope=scope_key('registry',url,[sorted(hosts),kind,code,name]))
                raw=canonical_curriculum(received,code,name) if kind=='csv' else canonical_html(received,code,name) if kind=='html' else received
            university,rows,digest=reviewed_rows(raw)
            result={'university':university,'course_count':len(rows),'sha256':digest,'courses':rows,'source_sha256':hashlib.sha256(received).hexdigest()}
            if options['apply_digest']:result=apply_registry(raw,options['apply_digest'])
        except (ValueError,OSError,TimeoutError,csv.Error) as exc:raise CommandError('Curriculum source failed validation or review; no import committed.') from exc
        self.stdout.write(json.dumps(result,ensure_ascii=False))
