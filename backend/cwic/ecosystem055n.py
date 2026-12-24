"""Online authorized search and recommendations. No private record upload or cross-scope search."""
from .career_visibility056 import visible, funding_data
from django.db.models import Q
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .views import access,member,circle_query
from .academic_scope052 import user_audience
from .models import Opportunity,OpportunityCriteria,WorkLifeTool,AcademicCourse
from .eligibility_rules055 import match
from .policy import safe_worklife_url
from .search_rules055n import query_terms,tool_score

def private(data,status=200):
    r=Response(data,status=status);r['Cache-Control']='private, no-store';return r

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def search(request):
    if not request.user.is_active or not request.user.email_verified:return private({},403)
    try:terms=query_terms(request.query_params.get('q',''))
    except ValueError:return private({'detail':'Enter 2–80 characters'},400)
    m=member(request.user);results=[]
    def searchable(feature):
        return access(request,feature)
    def filtered(q,fields):
        for term in terms:
            condition=Q()
            for field in fields:condition|=Q(**{field+'__icontains':term})
            q=q.filter(condition)
        return q
    def add(q,kind,fields):
        for row in q.order_by('-pk')[:20]:results.append({'id':row.pk,'kind':kind,'title':getattr(row,'title',getattr(row,'name',''))})
    if searchable('connect'):add(filtered(user_audience(request.user),('title','body')),'notice',())
    if m and searchable('circles'):add(filtered(circle_query(m),('title',)),'circle',())
    if searchable('opportunities'):
        q=visible(user=request.user)
        add(filtered(q,('title','category')),'opportunity',())
    if searchable('worklife'):
        for row in filtered(WorkLifeTool.objects.filter(active=True),('name','category')).order_by('pk')[:20]:
            if safe_worklife_url(row.url):results.append({'id':row.pk,'kind':'tool','title':row.name,'url':row.url})
    if not access(request,'account'):return private({},403)
    features={'notice':'connect','circle':'circles','opportunity':'opportunities','tool':'worklife'}
    permitted={kind:searchable(feature) for kind,feature in features.items()}
    return private({'results':[row for row in results if permitted.get(row['kind'],False)],'limit_per_category':20})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def recommendations(request):
    return recommendation_data(request)


def recommendation_data(request):
    from .views import opportunity_access
    if not opportunity_access(request):return private({},403)
    try: return private(recommendation_rows(request.user,query=request.query_params.get('q',''),category=request.query_params.get('category','')))
    except ValueError:return private({'detail':'Invalid opportunity filter'},400)
    except PermissionError: return private({},403)

def recommendation_rows(user, *, query="", category=""):
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    from .access056 import decisions
    from accounts.academic_workspace_r141 import fresh_user
    user=fresh_user(user,'opportunities')
    m=member(user);now=timezone.now()
    from .career_pipeline_m04 import catalogue_filters
    query,category=catalogue_filters(query,category)
    candidates=visible(now,user=user)
    if query:candidates=candidates.filter(title__icontains=query)
    if category:candidates=candidates.filter(category=category)
    q=OpportunityCriteria.objects.filter(opportunity__in=candidates).select_related('opportunity','opportunity__assessment__source').prefetch_related('departments').order_by('opportunity__deadline','pk')[:200]
    from .eligibility_rules055 import reviewed_match
    from .views import opportunity_payload
    ranked=[]
    for c in q:
        o=c.opportunity
        r=reviewed_match(o,c,m)
        if r['status']=='criteria_mismatch':continue
        ranked.append(opportunity_payload(o,now)|{'status':r['status'],'reasons':r['reasons']})
    from .career_rules056 import recommendation_order
    ranked.sort(key=lambda row:recommendation_order(row['status'],row['deadline'],row['id']))
    # Automatically published opportunities need not wait for manual criteria entry to be discoverable.
    # Preserve reviewed academic mismatches: fallback only where reviewed criteria do not exist.
    if len(ranked)<30:
        from django.db.models import F
        fallback=candidates.exclude(pk__in=OpportunityCriteria.objects.values('opportunity_id')).select_related('assessment__source').order_by(F('deadline').asc(nulls_last=True),'pk')[:30-len(ranked)]
        for o in fallback:
            ranked.append(opportunity_payload(o,now)|reviewed_match(o,None,m))
    ranked.sort(key=lambda row:recommendation_order(row['status'],row['deadline'],row['id']))
    fresh_user(user,'opportunities')
    return {'results':ranked[:30],'notice':'Bounded advisory matches and verified discovery suggestions, not eligibility guarantees. Review official criteria. Unknown or missing academic criteria are labelled.'}

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def contextual_tools(request):
    if not access(request,'worklife'):return private({},403)
    context=request.query_params.get('context','')
    try:terms=query_terms(context)
    except ValueError:return private({'detail':'Invalid context'},400)
    rows=[]
    for t in WorkLifeTool.objects.filter(active=True).order_by('pk')[:5000]:
        if not safe_worklife_url(t.url):continue
        score=tool_score(terms,t.name,t.category)
        if score:rows.append((score,t.tool_id,t))
    payload={'results':[{'title':t.name,'url':t.url,'category':t.category} for _,_,t in sorted(rows,key=lambda x:(-x[0],x[1]))[:10]]}
    if not access(request,'worklife'):return private({},403)
    return private(payload)
