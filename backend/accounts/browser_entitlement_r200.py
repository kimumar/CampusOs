"""Browser projection witness, not a new entitlement authority or offline grant.

Fresh backing-session identity and canonical decisions at entry and publication.
The opaque witness only invalidates a view; it never authorizes a feature/action.
"""
import json
from importlib import import_module
from django.conf import settings
from django.contrib.auth import SESSION_KEY, HASH_SESSION_KEY
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils import timezone
from .models import StudentUser, StudentProfile
from .remote_enforcement_m11_r36 import pending_required
from cwic.access056 import decisions


def current_student(request):
    actor=request.user
    if not getattr(actor,'is_authenticated',False):raise PermissionError('Student session required')
    user=StudentUser.objects.filter(pk=actor.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    key=request.session.session_key
    if not user or not key:raise PermissionError('Student session unavailable')
    stored=import_module(settings.SESSION_ENGINE).SessionStore(session_key=key).load()
    if str(stored.get(SESSION_KEY,''))!=str(user.pk) or not constant_time_compare(stored.get(HASH_SESSION_KEY,''),user.get_session_auth_hash()):
        raise PermissionError('Student session changed')
    return user


def witness_material(state, *, identity, session, legal, university, memberships, commercial, quota):
    # Exclude time-of-read and volatile counters. Include exact grant ends, scope,
    # identity and the actual canonical decision, not client-supplied tier flags.
    keys=('state','paid_access','academic_access','expires_at','paid_expires_at','lifetime','features','paid_features','maintenance_mode','remote_disabled_features')
    return json.dumps({'identity':identity,'session':session,'access':{k:state.get(k) for k in keys},'legal':legal,'university':university,'memberships':memberships,'commercial':commercial,'quota':quota},sort_keys=True,separators=(',',':'),default=str)


def snapshot(request, user=None):
    from cwic.models import AcademicMembership, ClassMembershipR182
    from .commercial_availability_m27c import current as commercial_current
    from .academic_quota_m24 import current as quota_current
    user=current_student(request) if user is None else user
    now=timezone.now(); state=decisions(user,now)
    if not state['features'].get('account'):raise PermissionError('Account unavailable')
    selected=StudentProfile.objects.filter(user_id=user.pk).values_list('selected_university_id',flat=True).first()
    memberships=[list(AcademicMembership.objects.filter(user=user,verified=True).order_by('pk').values_list('pk','unit_id','level')),list(ClassMembershipR182.objects.filter(user=user).order_by('pk').values_list('pk','unit_id','level'))]
    legal=[pending_required(user,{'terms','privacy'}),pending_required(user,{'campus-gigs-disclaimer'}),pending_required(user,{'subscription-refund'})]
    material=witness_material(state,identity=[str(user.pk),str(user.browser_security_epoch)],session=request.session.session_key,legal=legal,university=selected,memberships=memberships,commercial=commercial_current()[0],quota=quota_current()[0])
    ends=[x for x in (state.get('expires_at'),state.get('paid_expires_at')) if x is not None and x>now]
    return {'token':salted_hmac('cw.browser.entitlement.r200',material,algorithm='sha256').hexdigest(), 'expiry_ms':int(min(ends).timestamp()*1000) if ends else 0}


def unchanged(before,after):
    return bool(before and after and constant_time_compare(before['token'],after['token']))
