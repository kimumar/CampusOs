"""Read-only student support projections. No model or payment operation.
Never accepts a different subject, reference number or supplied account state.
"""
from .support_rules_r180 import TOPICS


def investigate(user,topic):
    if topic not in TOPICS:raise ValueError('Unknown support topic')
    if topic not in ('subscription','billing','gigs_access','ai_availability','withdrawal','referrals','class_membership','opportunities_access','commissions','cgpa_help'):return None
    from cwic.access056 import decisions
    from accounts.remote_enforcement_m11_r36 import permits_feature_content
    from django.utils import timezone
    now=timezone.now()
    state=decisions(user,now)
    if topic in ('subscription','billing'):
        return {'paid_access':state['paid_access'],'recorded_state':state['state']}
    if topic in ('gigs_access','opportunities_access'):
        feature='gigs' if topic=='gigs_access' else 'opportunities'
        return {'paid_access':state['paid_access'],topic:permits_feature_content(user,feature,now)}
    if topic=='cgpa_help':return {'available':permits_feature_content(user,'cgpa',now)}
    if topic=='ai_availability':
        from cwic.ai_quota_m25b import generation_status
        from cwic.model_policy_r99 import configured_policy
        quota=generation_status(user)
        return {'model_ready':configured_policy() is not None,'enabled':quota['enabled'],'daily_remaining':quota['daily_remaining'],'monthly_remaining':quota['monthly_remaining']}
    if topic=='class_membership':
        from cwic.models import AcademicMembership,ClassMembershipR182
        return {'member':AcademicMembership.objects.filter(user=user,verified=True).exists(),'joined_group':ClassMembershipR182.objects.filter(user=user).exists(),'available':permits_feature_content(user,'connect',now)}
    if topic=='referrals':
        from accounts.models import StudentReferralAttribution
        return {'recorded':StudentReferralAttribution.objects.filter(referrer=user).count()}
    if topic in ('withdrawal','commissions'):
        from accounts.withdrawals_m01 import enabled,valid_student,wallet
        from accounts.models import StudentWithdrawalM01
        w=wallet(user);hold=bool(w.get('new_policy_hold') or w.get('withdrawal_hold'))
        if topic=='commissions':return {'hold':hold}
        return {'hold':hold,'enabled':bool(enabled() and valid_student(user)),'pending':StudentWithdrawalM01.objects.filter(referrer=user,state__in=('requested','approved')).exists()}
