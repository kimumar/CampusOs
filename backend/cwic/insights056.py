from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import DailyInsight056
from .insight_rules056 import valid_brief

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def daily_insights(request):
    now=timezone.now()
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    if not permits_feature_content(request.user,'academics',now):return Response(status=403)
    from accounts.remote_m11_r12 import permits_notification
    if not permits_notification('insight'):
        response=Response({'results':[]});response['Cache-Control']='private, no-store';return response
    results=[]
    for row in DailyInsight056.objects.filter(approved=True,published_at__lte=now,expires_at__gt=now).order_by('-published_at','-id')[:20]:
        if valid_brief(row.title,row.body,row.publisher,row.source_url,row.published_at,row.expires_at,now):
            results.append({'title':row.title,'body':row.body,'publisher':row.publisher,'source_url':row.source_url,'published_at':row.published_at,'expires_at':row.expires_at})
        if len(results)>=5:break
    from .knowledge056 import current
    from .knowledge_rules056 import normal
    urls={r['source_url'] for r in results}; bodies={normal(r['body']) for r in results}
    for row in current(now):
        if len(results)>=5:break
        if row['source_url'] in urls or normal(row['body']) in bodies:continue
        results.append(row);urls.add(row['source_url']);bodies.add(normal(row['body']))
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    if fresh_content_state(request.user,'academics') is None:
        response=Response(status=403);response['Cache-Control']='private, no-store';return response
    if not permits_notification('insight'):results=[]
    response=Response({'results':results});response['Cache-Control']='private, no-store';return response
