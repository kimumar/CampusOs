from django import template
from django.conf import settings
from django.urls import reverse, NoReverseMatch
from accounts.owner_navigation056 import available
from accounts.owner_filters056 import parse, link, WINDOWS, THEMES, ACADEMIC_SCOPE
register=template.Library()

def context_for(context):
    request=context.get('request'); user=getattr(request,'user',None)
    if not user or not (user.is_authenticated and user.is_active and user.is_staff and user.is_superuser): return {}
    # MFA enrollment/recovery pages intentionally do not use this shell. Existing middleware gates all other staff routes.
    if getattr(request,'path','')=='/control/security/mfa/': return {}
    filters=parse(request.GET)
    boards=[]
    for b in available(settings.CWIC_CANDIDATE_ENABLED,settings.CW_OWNER_MFA_REQUIRED,settings.CW_TRUST_ENABLED):
        if b.key=='reports' and not user.email_verified: continue
        try: url=reverse(b.route,args=b.args)
        except NoReverseMatch: continue
        boards.append({'key':b.key,'title':b.title,'group':b.group,'url':link(url,filters,scope=b.key in ACADEMIC_SCOPE or b.key=="directory") if b.route in ('cw_owner_domain056','cw_owner_directory056') or b.key in ('home','operations','readiness','jobs','sources','notices','representatives','payments','finance','referral','trust','governance') else url,'base_url':url,'description':b.description,'related':b.related,'active':request.path==url})
    by_key={b['key']:b for b in boards}; current=next((b for b in boards if b['active']),None)
    if current is None and request.path.startswith('/admin/'):
        current=next((b for b in boards if b['key']!='admin' and b['base_url'].startswith('/admin/') and request.path.startswith(b['base_url'])),None)
    scope_enabled=bool(settings.CWIC_CANDIDATE_ENABLED and current and current['key'] in (*ACADEMIC_SCOPE,'directory'))
    universities=[]
    if scope_enabled:
        from cwic.models import University
        universities=list(University.objects.order_by('name','code').values_list('code','name')[:200])
        if filters['university'] and filters['university'] not in {u[0] for u in universities}:
            universities+=list(University.objects.filter(code=filters['university']).values_list('code','name')[:1])
    groups={}
    for b in boards: groups.setdefault(b['group'],[]).append(b)
    return {'boards':boards,'by_key':by_key,'current':current,'groups':groups,'related':[by_key[k] for k in current['related'] if k in by_key] if current else [],'directory':by_key.get('directory'),'home':by_key.get('home'),'filters':filters,'scope_enabled':scope_enabled,'universities':universities,'windows':WINDOWS.items(),'themes':THEMES,'filter_supported':bool(current and (current['key']=='directory' or current['base_url'].startswith('/control/boards/'))),'filter_action': current['base_url'] if current else by_key['directory']['base_url'],'filter_query':request.GET.get('q','')[:100] if current and current['key']=='directory' else ''}

@register.inclusion_tag('accounts/owner_shell056.html',takes_context=True)
def owner_shell056(context): return context_for(context)

@register.simple_tag(takes_context=True)
def owner_registry056(context): return context_for(context)

@register.filter
def board_link056(mapping,key): return mapping.get(key) if mapping else None

@register.simple_tag(takes_context=True)
def drill056(context, key):
    request=context["request"]
    return link(request.path,parse(request.GET),scope=True,**({"status":key} if key else {}))
