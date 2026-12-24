"""Import reviewed employer career page URLs as lead proposals, not authorized sources."""
from django.core.management.base import BaseCommand,CommandError
from urllib.parse import urlsplit
from pathlib import Path
import json
from campus_gigs.duplicate_rules055l import canonical_application
class Command(BaseCommand):
    help='Validate a bounded owner-supplied JSON employer lead list. No retrieval or publication.'
    def add_arguments(self,p):p.add_argument('file')
    def handle(self,*args,**options):
        f=Path(options['file'])
        if not f.is_file() or f.stat().st_size>1000000:raise CommandError('Lead file must be smaller than 1 MB')
        rows=json.loads(f.read_text(encoding='utf-8'))
        if not isinstance(rows,list) or len(rows)>2000:raise CommandError('Expected up to 2000 employer leads')
        seen=set();out=[]
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('employer'),str) or not isinstance(row.get('url'),str):continue
            name=row['employer'].strip();url=canonical_application(row['url'])
            if not name or len(name)>200 or not url or urlsplit(url).query or url in seen:continue
            seen.add(url);out.append({'employer':name,'url':url,'state':'permission_review_required'})
        self.stdout.write(json.dumps({'valid':len(out),'leads':out},ensure_ascii=False))
