"""Optional consent records separate from contract acknowledgments. Never grant access from consent."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from .models import OptionalConsent055n,PolicyDocument
from .ecosystem055n import private

def current_consent(user,document):
    if not user.is_authenticated or not user.is_active or not user.email_verified:return False
    if not document.key.startswith('optional-') or document.published_at is None or document.published_at>timezone.now():return False
    if PolicyDocument.objects.filter(key=document.key,version__gt=document.version,published_at__lte=timezone.now()).exists():return False
    return OptionalConsent055n.objects.filter(user=user,document=document).order_by('-pk').values_list('granted',flat=True).first() is True

def purpose_allowed(user, purpose):
    """For optional processing only; callers must also check feature and scope.
    Missing, withdrawn, superseded or unknown optional purpose fails closed.
    No consent is inferred from subscription, terms acceptance or account status.
    """
    if not isinstance(purpose,str) or not purpose.startswith('optional-') or not 10<=len(purpose)<=80:return False
    if not user.is_authenticated or not user.is_active or not user.email_verified:return False
    doc=PolicyDocument.objects.filter(key=purpose,published_at__lte=timezone.now()).order_by('-version').first()
    return bool(doc and current_consent(user,doc))

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def consents(request):
    if not request.user.is_active or not request.user.email_verified:return private({},403)
    q=PolicyDocument.objects.filter(key__startswith='optional-',published_at__lte=timezone.now())
    if request.method=='POST':
        pid=request.data.get('id') if hasattr(request.data,'get') else None
        granted=request.data.get('granted') if hasattr(request.data,'get') else None
        if type(pid) is not int or not 0<pid<2**63 or type(granted) is not bool:return private({},400)
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().filter(pk=request.user.pk,is_active=True,email_verified=True).first()
            if user is None:return private({},403)
            doc=q.filter(pk=pid).first()
            if not doc:return private({},404)
            if q.filter(key=doc.key,version__gt=doc.version).exists():return private({'detail':'Policy superseded'},409)
            old=OptionalConsent055n.objects.filter(user=user,document=doc).order_by('-pk').first()
            if old is None or old.granted!=granted:OptionalConsent055n.objects.create(user=user,document=doc,granted=granted)
        return private({'granted':granted})
    latest={}
    for doc in q.order_by('key','-version').iterator():latest.setdefault(doc.key,doc)
    user=get_user_model().objects.filter(pk=request.user.pk,is_active=True,email_verified=True).first()
    if user is None:return private({},403)
    results=[{'id':d.pk,'title':d.title,'body':d.body,'version':d.version,'granted':current_consent(user,d)} for d in latest.values()]
    if not get_user_model().objects.filter(pk=user.pk,is_active=True,email_verified=True).exists():return private({},403)
    return private({'results':results})
