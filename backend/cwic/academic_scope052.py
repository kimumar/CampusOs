"""Class/level-only Campus Connect; academic membership is separate from ad preference."""
from django.utils import timezone
from .models import Announcement,PublishingGrant,FeatureSwitch

def institution_connect_enabled(university_id):
    return not FeatureSwitch.objects.filter(university_id=university_id,feature='connect',enabled=False).exists()


def audience(member):
    q=Announcement.objects.filter(university_id=member.unit.university_id,withdrawn=False,expires_at__gt=timezone.now())
    if not member.verified or not member.level or not institution_connect_enabled(member.unit.university_id):return q.none()
    return q.filter(unit=member.unit,faculty='',level=member.level,course__isnull=True)

def grants(user,member,lock=False,permission=None):
    q=PublishingGrant.objects.filter(user=user,university_id=member.unit.university_id,active=True,expires_at__gt=timezone.now(),kind='class',unit=member.unit,level=member.level,faculty='',course__isnull=True)
    if not member.verified or not member.level or not institution_connect_enabled(member.unit.university_id):return q.none()
    from .rep_authority_r178 import authorized_ids
    q=q.filter(pk__in=authorized_ids(member.unit_id,member.level,permission))
    return q.select_for_update() if lock else q

def grant_scope(g):
    if g.kind=='class' and g.unit_id and g.unit.university_id==g.university_id and not g.course_id and not g.faculty and g.level and g.level.strip():
        return dict(university_id=g.university_id,unit_id=g.unit_id,level=g.level)
    raise ValueError('Only authorized class/level publishing is available')


def user_audience(user):
    from .models import ClassMembershipR182,AcademicMembership
    m=ClassMembershipR182.objects.select_related('unit').filter(user=user).first()
    if m is not None:
        if not institution_connect_enabled(m.unit.university_id):return Announcement.objects.none()
        return Announcement.objects.filter(university_id=m.unit.university_id,unit_id=m.unit_id,level=m.level,faculty='',course__isnull=True,withdrawn=False,expires_at__gt=timezone.now())
    m=AcademicMembership.objects.select_related('unit').filter(user=user,verified=True).first()
    return audience(m) if m else Announcement.objects.none()


def recipient_ids(notice):
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from .models import ClassMembershipR182,AcademicMembership
    if not institution_connect_enabled(notice.university_id):return get_user_model().objects.none().values_list('pk',flat=True)
    explicit=ClassMembershipR182.objects.filter(unit_id=notice.unit_id,level=notice.level).values('user_id')
    legacy=AcademicMembership.objects.filter(verified=True,unit_id=notice.unit_id,level=notice.level).exclude(user_id__in=ClassMembershipR182.objects.values('user_id')).values('user_id')
    return get_user_model().objects.filter(is_active=True,email_verified=True,is_staff=False,is_superuser=False).filter(Q(pk__in=explicit)|Q(pk__in=legacy)).values_list('pk',flat=True)


# Request-local witnesses only: never serialize memberships or record IDs into
# chat results, logs, receipts or the inference context. Restrict reads to the
# existing audience predicates and at most three returned preview records.
def preview_scope(user,target):
    from .models import AcademicMembership,ClassMembershipR182
    academic=AcademicMembership.objects.filter(user=user,verified=True).values_list('pk','unit_id','level','updated_at','unit__university_id','unit__department_id').first()
    explicit=None
    if target in {'class group','class announcements'}:
        explicit=ClassMembershipR182.objects.filter(user=user).values_list('pk','unit_id','level','joined_at','unit__university_id','unit__department_id').first()
    selected=explicit or academic
    if target in {'class group','class announcements'} and selected and not institution_connect_enabled(selected[4]):
        raise PermissionError('Class audience unavailable')
    return (str(user.pk),academic,explicit)

def preview_witness(user,target,scope,*,rows=(),view=None):
    from .models import CircleMembership
    from accounts.remote_enforcement_m11_r36 import fresh_content_state
    feature='circles' if target=='study circles' else 'connect'
    if fresh_content_state(user,feature) is None:raise PermissionError('Preview access changed')
    expected=tuple((r['id'],r['title']) for r in rows)
    if len(expected)>3 or len({i for i,_ in expected})!=len(expected):raise PermissionError('Invalid preview witness')
    ids=[i for i,_ in expected]
    def records(current):
        if target=='class announcements':
            return tuple(user_audience(current).filter(pk__in=ids).order_by('pk').values_list('pk','title','unit_id','university_id','level','expires_at'))
        if target=='study circles':
            from .views import member,circle_query
            m=member(current)
            if m is None:raise PermissionError('Academic membership unavailable')
            return tuple(circle_query(m).filter(pk__in=ids).order_by('pk').values_list('pk','title','department_id','university_id','private'))
        raise PermissionError('Invalid preview target')
    def memberships(current,actual):
        private=[row[0] for row in actual if target=='study circles' and row[-1]]
        return tuple(CircleMembership.objects.filter(user=current,circle_id__in=private).order_by('circle_id').values_list('pk','circle_id','created_at')) if private else ()
    if preview_scope(user,target)!=scope:raise PermissionError('Academic audience changed')
    if target=='class group':
        from .class_invite_r182 import current as class_view
        if class_view(user)!=view:raise PermissionError('Class audience changed')
        def check(latest):
            return fresh_content_state(latest,feature) is not None and preview_scope(latest,target)==scope and class_view(latest)==view
        return check
    actual=records(user)
    if sorted(expected)!=sorted((r[0],r[1]) for r in actual):raise PermissionError('Preview audience changed')
    private_witness=memberships(user,actual)
    if target=='study circles' and len(private_witness)!=sum(bool(r[-1]) for r in actual):raise PermissionError('Private membership changed')
    def check(latest):
        if fresh_content_state(latest,feature) is None or preview_scope(latest,target)!=scope:return False
        current=records(latest)
        return current==actual and memberships(latest,current)==private_witness
    if not check(user):raise PermissionError('Preview audience changed')
    return check
