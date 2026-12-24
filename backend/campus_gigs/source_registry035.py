"""Import known board leads without claiming permission or changing existing sources."""
from .legacy_fence_r98 import fenced_atomic, worker_lock, ACTIVE
import json
from pathlib import Path
from django.db import transaction
from .models import JobSource
from .automation035 import board_config,ADAPTERS
from urllib.parse import urlsplit

# Discovery input is a reviewed list of official board URLs, not an arbitrary crawler.
PREFIXES={'greenhouse':'https://boards.greenhouse.io/','lever':'https://jobs.lever.co/','ashby':'https://jobs.ashbyhq.com/','smartrecruiters':'https://jobs.smartrecruiters.com/','workable':'https://apply.workable.com/'}

def register_leads(rows, dry_run=True):
    if not dry_run and ACTIVE.get() is None:
        from accounts.worker_run056y import WorkerStop
        with worker_lock() as held:
            if not held:raise WorkerStop('Recruitment registry writer busy; retry later')
            return register_leads(rows, dry_run=False)
    candidates=[]
    for row in rows:
        provider=row.get('provider');name=str(row.get('name','')).strip();url=row.get('base_url')
        if provider not in ADAPTERS or not name or len(name)>120:continue
        if not url and provider in PREFIXES:url=PREFIXES[provider]+str(row.get('board',''))
        if not url:continue
        obj=JobSource(name=name,base_url=url,access_method=provider)
        try:board_config(obj)
        except (ValueError,TypeError):continue
        candidates.append(obj)
    def key(obj):
        cfg=board_config(obj)
        if cfg.get('board'):return (cfg['provider'],cfg['board'].casefold())
        return (cfg['provider'],obj.base_url.rstrip('/'))
    created=0;known=0
    from contextlib import nullcontext
    with (nullcontext() if dry_run else fenced_atomic()):
        existing=set()
        for source in JobSource.objects.all():
            try:existing.add(key(source))
            except (ValueError,TypeError):continue
        names=set(JobSource.objects.values_list('name',flat=True))
        for obj in candidates:
            k=key(obj)
            if k in existing or obj.name in names:known+=1;continue
            existing.add(k);names.add(obj.name)
            if not dry_run:
                obj.enabled=False;obj.distribution_permitted=False;obj.terms_checked_at=None;obj.save()
            created+=1
    return {'new_leads':created,'known':known,'dry_run':dry_run}

def import_bundled():
    root=Path(__file__).resolve().parent/'discovery'/'sources.json'
    if not root.exists():return {'new_leads':0,'known':0}
    rows=json.loads(root.read_text(encoding='utf-8'))['sources']
    extra=root.with_name('board_leads035.json')
    if extra.exists():rows+=json.loads(extra.read_text(encoding='utf-8'))['sources']
    return register_leads(rows,False)
