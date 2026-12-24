from django.urls import path
from .refresh056 import VerifiedRefreshView, legacy_logout
from . import views, cloud_views, support_views
from campus_pulse import views as pulse_views
from .subscription_views055i import subscription
urlpatterns = [
    path("subscription/", subscription),
    path("academic-records/", cloud_views.academic_records),
    path("academic-progress/", pulse_views.upload_progress),
    path("community-pulse/<str:period>/", pulse_views.community_pulse),
    path("support-tickets/", support_views.create_ticket),
    path("staff-invitation/", __import__("accounts.staff_invitation_api_r178",fromlist=["api"]).api),
    path("register/", views.register),
    path("verify-email/", views.verify_email),
    path("verify-code/", views.verify_code),
    path("resend-verification/", views.resend_verification),
    path("login/", views.login),
    path("refresh/", VerifiedRefreshView.as_view()),
    path("logout/", legacy_logout),
    path("me/", views.me),
    path("profile/", views.profile),
    path("university-preference/", __import__("accounts.university_preference_views_m27a",fromlist=["api"]).api),
    path("my-invitation/", views.my_invitation),
    path("change-password/", views.change_password),
    path("password-reset/", views.request_password_reset),
    path("password-reset/confirm/", views.confirm_password_reset),
]

from django.conf import settings
if getattr(settings,'CW_TRUST_ENABLED',False):
    from cwic import trust052, restore_r109
    urlpatterns += [path("trust/restore/create-options/",restore_r109.create_options),path("trust/restore/create-finish/",restore_r109.create_finish),path("trust/restore/get-options/",restore_r109.get_options),path("trust/restore/get-finish/",restore_r109.get_finish),path("trust/logout-refresh/",restore_r109.logout_refresh)]
    # Replace the old token refresh route rather than creating a bypass.
    urlpatterns = [p for p in urlpatterns if str(p.pattern)!='refresh/']
    urlpatterns += [path('refresh/',trust052.LegacyRefreshView.as_view()),
        path('trust/challenge/',trust052.challenge),path('trust/login/',trust052.login),
        path('trust/refresh/',trust052.refresh),path('trust/devices/',trust052.devices),
        path('trust/logout/',trust052.logout),path('trust/entitlement/',trust052.entitlement),path('trust/oauth/',trust052.oauth),
        path('trust/link/',trust052.link_identity),path('trust/identities/',trust052.identities)]

if getattr(settings,'CW_TRUST_ENABLED',False):
    from cwic import recovery055d, integrity055d
    urlpatterns += [path('trust/recovery/start/',recovery055d.request_recovery),path('trust/recovery/finish/',recovery055d.finish_recovery),path('trust/integrity/challenge/',integrity055d.integrity_challenge),path('trust/integrity/verify/',integrity055d.integrity_verify)]

if getattr(settings,'CW_TRUST_ENABLED',False):
    from cwic.android_key055e import android_challenge,android_verify
    urlpatterns += [path('trust/android-key/challenge/',android_challenge),path('trust/android-key/verify/',android_verify)]

if getattr(settings,'CW_TRUST_ENABLED',False):
    from cwic import browser_oidc055f
    urlpatterns += [path('trust/browser/start/',browser_oidc055f.start),path('trust/browser/poll/',browser_oidc055f.poll),path('trust/browser/<str:provider>/callback/',browser_oidc055f.callback)]

if getattr(settings,'CW_TRUST_ENABLED',False):
    from cwic.trust_review055f import appeal
    urlpatterns += [path('trust/trial-appeal/',appeal)]
    from cwic.device_retirement055h import retire_device
    urlpatterns += [path('trust/device-retire/',retire_device)]

from . import commerce_views_m01
urlpatterns += [path("commerce/play/status/",commerce_views_m01.play_status),path("commerce/play/verify/",commerce_views_m01.play_verify),path("commerce/earnings/",commerce_views_m01.student_earnings)]
urlpatterns += [path('commerce/withdrawals/',commerce_views_m01.withdrawals)]

urlpatterns += [path('commerce/play/reserve/',commerce_views_m01.play_reserve)]

from .dashboard_sync_m16 import account_dashboard_api
urlpatterns += [path('commerce/dashboard/', account_dashboard_api, name='cw_account_dashboard_m16')]

# M02 uses the existing verified auth API, without enabling unrelated CWIC routes.
from .assessment_guard_views_r155 import api_access
urlpatterns += [path('academic/assessment-access/',api_access)]
from cwic.academic_views_m02 import exam_rescue_preview
urlpatterns += [path('academic/exam-rescue/preview/', exam_rescue_preview)]
from .dashboard_layout_r86 import dashboard_layout
urlpatterns += [path('academic/dashboard-layout/',dashboard_layout)]
from .academic_quota_views_m24 import record_local
urlpatterns += [path('academic/usage/',record_local)]

from . import question_catalogue_m02
urlpatterns += [path('academic/questions/',question_catalogue_m02.catalogue),path('academic/questions/score/',question_catalogue_m02.score)]

from .growth_server_m03 import growth
urlpatterns += [path('growth/goals/',growth)]

from .community_credential_m48b import public_verify as community_training_verify_m48b
urlpatterns += [path('growth/community-training/verify/<str:token>/',community_training_verify_m48b,name='cw_community_training_verify_m48b')]
from .business_views_m09 import student_api as ambassador_api_m12, community_api as community_ambassador_api_m48a
urlpatterns += [path('growth/ambassadors/',ambassador_api_m12),path('growth/community-ambassadors/',community_ambassador_api_m48a)]

from .policy_invalidation_m09_r33 import account_revision
urlpatterns += [path('commerce/policy-revision/', account_revision, name='cw_account_policy_revision_m09')]

# Legal access remains available even when optional CWIC features are disabled.
from cwic.collaboration import policies as legal_policies_r36
urlpatterns += [path("policies/",legal_policies_r36)]
from .academic_quota_views_m24 import usage_status, active_local
urlpatterns += [path('academic/usage/status/',usage_status),path('academic/usage/active/',active_local)]

from .merchant_directory_views_r69 import student as student_deals_r69
urlpatterns += [path('campus/student-deals/',student_deals_r69)]

from .group_d_views_r70 import competitions, placement
urlpatterns += [path('campus/sponsored-challenges/',competitions),path('campus/commercial-placement/',placement)]

# AI08 optional local generation; disabled unless explicitly configured.
from cwic.academic_assistant_views_r90 import academic_generation
urlpatterns += [path('academic/assistant/generate/', academic_generation)]

from .academic_sync_r98 import metadata_sync
urlpatterns += [path("academic/metadata-sync/",metadata_sync)]

from .brain_sync_r105 import brain_sync
from .student_recovery_r138 import private_deletion_sync
urlpatterns += [path("academic/brain-sync/",brain_sync,name="cw_brain_sync_r105"),path("student/private-deletion-sync/",private_deletion_sync,name="cw_student_private_deletion_sync_r274")]

from .league_views_r105 import student as university_league_r105
urlpatterns += [path('campus/university-league/',university_league_r105)]

from cwic.chat_api_r161 import chat as campus_ai_chat_r161
urlpatterns += [path("academic/assistant/chat/", campus_ai_chat_r161)]

from .group_d_views_r70 import placement_media
urlpatterns += [path("campus/commercial-placement/<slug:token>/<slug:field>/",placement_media)]

from cwic.visual_api_r180 import visual as academic_visual_r180
urlpatterns += [path("academic/assistant/visual/",academic_visual_r180)]

from .support_chat_views_r180 import chat as support_chat_r180
urlpatterns += [path("support-chat/",support_chat_r180)]

from cwic.vision_api_r187 import image_input
urlpatterns += [path("academic/assistant/image-input/", image_input)]
