"""Inventory actual resolved routes for action-level review; not an audit certificate."""
import hashlib
import inspect
import json
from pathlib import Path
from django.core.management.base import BaseCommand
from django.urls import get_resolver,URLResolver,URLPattern

class Command(BaseCommand):
    help='Enumerate actual routes and callback source hashes for commercial and entitlement review.'
    def handle(self,*args,**options):
        rows=[]
        def walk(patterns,prefix=''):
            for item in patterns:
                route=prefix+str(item.pattern)
                if isinstance(item,URLResolver):walk(item.url_patterns,route)
                elif isinstance(item,URLPattern):
                    callback=item.callback
                    actual=getattr(callback,'cls',None) or getattr(callback,'view_class',None) or inspect.unwrap(callback)
                    try:
                        file=inspect.getsourcefile(actual);fingerprint=hashlib.sha256(Path(file).read_bytes()).hexdigest() if file else None
                    except (OSError,TypeError):fingerprint=None
                    actions=getattr(callback,'actions',None) or {}
                    methods=sorted(actions) if actions else sorted(m for m in (getattr(actual,'http_method_names',[]) or []) if callable(getattr(actual,m,None)))
                    def names(key):return [getattr(c,'__module__','')+'.'+getattr(c,'__qualname__',str(c)) for c in (getattr(actual,key,[]) or [])]
                    rows.append({'route':route,'callback':getattr(actual,'__module__','')+'.'+getattr(actual,'__qualname__',''),'declared_methods':methods or None,'method_actions':dict(sorted(actions.items())),'permission_classes':names('permission_classes'),'authentication_classes':names('authentication_classes'),'method_policy_review_required':True,'source_sha256':fingerprint,'requires_action_review':True})
        walk(get_resolver().url_patterns)
        self.stdout.write(json.dumps({'routes':sorted(rows,key=lambda r:(r['route'],r['callback'])),'route_count':len(rows),'audit_certified':False},sort_keys=True))
