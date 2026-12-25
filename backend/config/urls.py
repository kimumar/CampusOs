from django.urls import path, include
from django.contrib import admin
from campus_gigs.owner035 import intelligence as job_intelligence035
from django.http import JsonResponse
from accounts import partner_views, views as account_views, student_invite_views, owner_dashboard
from accounts import owner_views056, infra_owner_r112, executive_views_r175, executive_action_views_r176
from accounts import web_portal, launch_views, partner_access, cv_builder034, referral_tracking, referral_analytics, legal_views056

from accounts import student_web_r133 as student_web
from accounts import support_web_r182
from accounts import student_opportunities_r137 as student_opportunities
from accounts import student_recovery_r138 as student_recovery

from accounts import academic_web_r141 as academic_web, planning_web_r156, generation_web_r158, chat_web_r161
from cwic.vision_api_r187 import browser_input as academic_image_input_r187
from accounts import campus_life_web_r142 as campus_life_web
from accounts import study_material_web_r143 as material_web
from accounts import revision_web_r146 as revision_web

from accounts import competition_web_r144 as competition_web
from accounts import assessment_web_r147, coding_web_r149, finalist_web_r153, assessment_guard_views_r155

from accounts import class_web_r182, collaboration_web_r241, pwa_web_r248, student_hub_web_r249, student_profile_web_r251
urlpatterns = [
    path("app/student-hub/", student_hub_web_r249.hub, name="cw_student_hub_r249"),
    path("app/student-hub/<str:section>/", student_hub_web_r249.hub, name="cw_student_hub_section_r249"),
    path("app/profile/", student_hub_web_r249.profile, name="cw_student_profile_r249"),
    path("app/profile/notifications/", student_profile_web_r251.inbox, name="cw_student_inbox_r251"),
    path("app/profile/referrals/", student_profile_web_r251.referrals, name="cw_student_referrals_r251"),
    path("app/profile/security/", student_profile_web_r251.security, name="cw_student_security_r251"),
    path("app/overview-placement/<str:host>/", student_hub_web_r249.interaction, name="cw_overview_placement_r249"),
    path("app/manifest.webmanifest", pwa_web_r248.manifest, name="cw_pwa_manifest_r248"),
    path("app/pwa-worker.js", pwa_web_r248.worker, name="cw_pwa_worker_r248"),
    path("app/pwa/r248/<str:name>", pwa_web_r248.asset, name="cw_pwa_asset_r248"),
    path("control/executive-ai/configuration/", executive_action_views_r176.workspace, name="cw_owner_executive_config_r176"),
    path("control/support-drafts/<int:ticket_id>/<int:draft_id>/", __import__("accounts.owner_review_views_r178",fromlist=["support"]).support,name="cw_owner_support_draft_r178"),
    path("control/class-publishing-history/", __import__("accounts.owner_review_views_r178",fromlist=["representatives"]).representatives,name="cw_owner_rep_history_r178"),
    path("control/executive-ai/", executive_views_r175.workspace, name="cw_owner_executive_r175"),
    path("control/support-queue/", executive_views_r175.workspace, name="cw_owner_support_queue_r245"),
    path("app/campus-ai/",chat_web_r161.workspace,name="cw_student_chat_r161"),
    path("app/campus-ai/image-input/",academic_image_input_r187,name="cw_student_image_input_r187"),
    path("app/support/",support_web_r182.workspace,name="cw_student_support_r182"),
    path("app/class-invite/",class_web_r182.workspace,name="cw_student_class_r182"),
    path("app/campus-life/competitions/<str:cid>/verification/",finalist_web_r153.student,name="cw_finalist_student_r153"),
    path("control/competition-verification/<str:cid>/",finalist_web_r153.review,name="cw_finalist_review_r153"),
    path("app/campus-life/competitions/<str:cid>/coding/",coding_web_r149.student,name="cw_student_coding_r149"),
    path("control/coding-review/<str:cid>/",coding_web_r149.judging,name="cw_coding_judging_r149"),
    path("app/academic/assessment-access/",assessment_guard_views_r155.browser_access,name="cw_assessment_access_r155"),
    path("app/academic/practice/",assessment_web_r147.practice,name="cw_student_practice_r147"),
    path("app/campus-life/competitions/<str:cid>/assessment/",assessment_web_r147.championship,name="cw_student_timed_r147"),
    path("app/campus-life/competitions/", competition_web.workspace, name="cw_student_competitions_r144"),
    path("app/revision/", revision_web.workspace, name="cw_student_revision_r146"),
    path("app/revision/<str:section>/", revision_web.workspace, name="cw_student_revision_section_r146"),
    path("app/study-circles/", collaboration_web_r241.workspace, name="cw_student_circles_r241"),
    path("app/study-circles/<int:pk>/", collaboration_web_r241.workspace, name="cw_student_circle_r241"),
    path("app/study-circles/<int:pk>/material/<int:pid>/", collaboration_web_r241.material, name="cw_student_circle_material_r241"),
    path("app/materials/", material_web.workspace, name="cw_student_materials_r143"),
    path("app/materials/<str:section>/", material_web.workspace, name="cw_student_material_section_r143"),
    path("app/campus-life/", campus_life_web.workspace, name="cw_student_campus_life_r142"),
    path("app/campus-life/<str:section>/", campus_life_web.workspace, name="cw_student_campus_section_r142"),
    path("app/academic/assistant/", generation_web_r158.workspace, name="cw_student_generation_r158"),
    path("app/academic/planning/", planning_web_r156.workspace, name="cw_student_planning_r156"),
    path("app/academic/", academic_web.workspace, name="cw_student_academic_home_r141"),
    path("app/academic/<str:kind>/", academic_web.workspace, name="cw_student_academic_r141"),
    path("app/recovery/", student_recovery.recovery, name="cw_student_recovery_r138"),
    path("app/recovery/sync/", student_recovery.sync, name="cw_student_recovery_sync_r138"),
    path("app/react-preview/", __import__("accounts.react_preview_r369", fromlist=["preview"]).preview, name="cw_react_preview_r369"),
    path("app/react-preview/bootstrap/", __import__("accounts.react_preview_r369", fromlist=["bootstrap"]).bootstrap, name="cw_react_bootstrap_r369"),
    path("app/react-preview/summary/", __import__("accounts.react_preview_r369", fromlist=["summary"]).summary, name="cw_react_summary_r369"),
    path("app/react-preview/courses/", __import__("accounts.react_preview_r369", fromlist=["courses"]).courses, name="cw_react_courses_r369"),
    path("app/react-preview/protected-sync/", __import__("accounts.protected_sync_r371", fromlist=["protected_sync"]).protected_sync, name="cw_react_protected_sync_r371"),
    path("app/staff-invitation/", __import__("accounts.staff_invitation_views_r177",fromlist=["invitation_page"]).invitation_page,name="cw_staff_invitation_r177"),
    path("app/entitlement-check/", student_web.entitlement_check, name="cw_student_entitlement_r200"),
    path("app/", student_web.home, name="cw_student_home_r133"),
    path("app/university-preference/", __import__("accounts.university_preference_views_m27a",fromlist=["page"]).page,name="cw_university_preference_m27a"),
    path("app/sign-in/", student_web.sign_in, name="cw_student_sign_in_r133"),
    path("app/gigs/", student_web.gigs, name="cw_student_gigs_r133"),
    path("app/gigs/<int:pk>/", student_web.detail, name="cw_student_gig_detail_r133"),
    path("app/gigs/<int:pk>/save/", student_web.save_job, name="cw_student_gig_save_r133"),
    path("app/gigs/<int:pk>/promoted/", student_web.promoted, name="cw_student_gig_promoted_r133"),
    path("app/gigs/preference/", student_web.preference, name="cw_student_gig_preference_r133"),
    path("app/opportunities/", student_opportunities.opportunities, name="cw_student_opportunities_r137"),
    path("app/opportunities/<int:pk>/", student_opportunities.opportunity_detail, name="cw_student_opportunity_detail_r137"),
    path("app/opportunities/<int:pk>/track/", student_opportunities.opportunity_track, name="cw_student_opportunity_track_r137"),
    path("app/logout/", student_web.sign_out, name="cw_student_logout_r133"),
    path("", launch_views.landing, name="cw_home"),
    path("welcome/", launch_views.welcome, name="cw_welcome"),
    path("privacy/", legal_views056.privacy_policy, name="cw_privacy_policy"),
    path("terms/", legal_views056.terms_of_service, name="cw_terms_of_service"),
    path("account-deletion/", legal_views056.account_deletion, name="cw_account_deletion"),
    path("cv/", cv_builder034.cv_builder, name="cw_cv_builder"),
    path("join/", web_portal.join, name="cw_join"),
    path("join/verify/", web_portal.verify, name="cw_join_verify"),
    path("join/verify/resend/", web_portal.resend_verification, name="cw_resend_verification"),
    path("join/login/", web_portal.web_login, name="cw_join_login"),
    path("join/forgot-password/", web_portal.forgot_password, name="cw_forgot_password"),
    path("billing/", web_portal.billing, name="cw_billing"),
    path("billing/return/", web_portal.payment_return, name="cw_billing_return"),
    path("billing/webhook/", web_portal.paystack_webhook, name="cw_paystack_webhook"),
    path("billing/opay/webhook/", web_portal.opay_webhook, name="cw_opay_webhook"),
    path("subscription/unsubscribe/<str:token>/", web_portal.unsubscribe, name="cw_unsubscribe"),
    path("admin/", admin.site.urls),
    path("control/infrastructure-budget/", infra_owner_r112.dashboard, name="cw_infra_owner_r112"),
    path("control/boards/", owner_views056.directory, name="cw_owner_directory056"),
    path("control/boards/<slug:board>/", owner_views056.domain, name="cw_owner_domain056"),
    path("control/", owner_dashboard.dashboard, name="campus_owner_dashboard"),
    path("control/jobs/", job_intelligence035, name="cw_job_intelligence035"),
    path("control/payments/reconcile/", __import__("accounts.paystack_reconcile035", fromlist=["dashboard"]).dashboard, name="cw_paystack_audit035"),
    path("control/health/", launch_views.readiness, name="cw_launch_readiness"),
    path("invite/<str:code>/", student_invite_views.invite_redirect, name="student_invite_redirect"),
    path("reset-password/", account_views.password_reset_page, name="password_reset_page"),
    path("health/", lambda request: JsonResponse({"status":"ok"})),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/gigs/", include("campus_gigs.urls")),
    path("r/<str:code>/", referral_tracking.referral_redirect, name="referral_redirect"),
    path("partners/analytics/", referral_analytics.analytics, name="partner_analytics"),
    path("partners/activate/<str:uidb64>/<str:token>/", partner_access.activate, name="cw_partner_activate"),
    path("partners/login/", partner_views.partner_login, name="partner_login"),
    path("partners/", partner_views.partner_dashboard, name="partner_dashboard"),
    path("partners/logout/", partner_views.partner_logout, name="partner_logout"),
]

from django.conf import settings as cw_settings
from cwic.opportunity_owner056v import status as opportunity_status056v, dashboard as opportunity_dashboard056y
from accounts.worker_owner056y import dashboard as worker_dashboard056y
from cwic.publisher_owner056y import console as publisher_console056y
urlpatterns += [path('control/opportunities/publishers/',publisher_console056y,name='cw_publishers056y'),path('control/opportunities/',opportunity_dashboard056y,name='cw_opportunity_dashboard056y'),path('control/workers/',worker_dashboard056y,name='cw_workers056y')]
urlpatterns += [path('control/opportunities/status/', opportunity_status056v, name='cw_opportunity_status056v')]
if getattr(cw_settings, 'CWIC_CANDIDATE_ENABLED', False):
    urlpatterns += [path('api/v1/cwic/', include('cwic.urls'))]
elif cw_settings.CW_OPPORTUNITIES_ENABLED:
    urlpatterns += [path('api/v1/cwic/', include('cwic.opportunity_urls056'))]
if getattr(cw_settings, 'CWIC_CANDIDATE_ENABLED', False):
    from cwic import owner as cwic_owner
    urlpatterns += [path('control/cwic/',cwic_owner.dashboard,name='cw_owner_operations'),path('control/cwic/export/<str:kind>/',cwic_owner.export)]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.audit051 import audit_package,reconcile_finance
    urlpatterns += [path('control/cwic/audit-package/',audit_package),path('control/cwic/reconcile-finance/',reconcile_finance)]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.owner_finance053 import finance_console,download_evidence
    urlpatterns += [path('control/cwic/finance/',finance_console,name='cw_owner_finance'),path('control/cwic/evidence/<str:digest>/',download_evidence)]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.governance054 import owner_governance
    urlpatterns += [path('control/cwic/governance/',owner_governance,name='cw_owner_governance')]

from .local_health055 import local_health, local_readiness056
urlpatterns += [path("local-health055/", local_health), path("local-readiness056/", local_readiness056)]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.report_access055c import report_access
    urlpatterns += [path('control/cwic/reports/',report_access,name='cw_owner_reports')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.institution_owner055c import review_notices
    urlpatterns += [path('control/cwic/institutional-notices/',review_notices,name='cw_owner_notices')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.owner_mfa055d import mfa
    urlpatterns += [path('control/security/mfa/',mfa,name='cw_owner_mfa')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.trust_review055f import console
    urlpatterns += [path('control/security/trust/',console,name='cw_owner_trust')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.incident055g import console as incident_console
    urlpatterns += [path('control/security/incidents/',incident_console,name='cw_owner_incidents')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.community055n import owner_invite
    urlpatterns += [path('control/cwic/representative-invites/',owner_invite,name='cw_owner_invites')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.source_overview055n import registry as shared_registry
    urlpatterns += [path('control/cwic/source-inventory/',shared_registry,name='cw_owner_source_json')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.source_overview055n import registry_board
    urlpatterns += [path('control/cwic/sources/',registry_board,name='cw_owner_sources056')]

if cw_settings.CWIC_CANDIDATE_ENABLED:
    from cwic.recovery_owner056 import replay as replay056
    urlpatterns += [path('control/recovery/replay/<int:pk>/',replay056,name='cw_owner_replay056')]

from accounts import commerce_views_m01
urlpatterns += [path("billing/test-renewal/",commerce_views_m01.test_renewal,name="cw_test_renewal_m01"), path("control/commerce/",commerce_views_m01.owner_commerce,name="cw_owner_commerce_m01")]
urlpatterns += [path('control/commerce/withdrawals/',commerce_views_m01.owner_withdrawals,name='cw_owner_withdrawals_m01')]

from accounts.rtdn_m01 import push as commerce_rtdn_push
urlpatterns += [path('billing/google/rtdn/',commerce_rtdn_push,name='cw_google_rtdn_m01')]

urlpatterns += [path('billing/renewal/',commerce_views_m01.live_renewal,name='cw_live_renewal_m01')]

from accounts.question_catalogue_m02 import manage as question_catalogue_manage
urlpatterns += [path('control/academic/questions/',question_catalogue_manage,name='cw_owner_questions_m02')]
from accounts.academic_quota_views_m24 import control as academic_quota_control
urlpatterns += [path('control/academic/allowances/',academic_quota_control,name='cw_owner_academic_quota_m24')]

from accounts.growth_campaigns_m03 import manage as growth_campaign_manage
urlpatterns += [path('control/growth/campaigns/',growth_campaign_manage,name='cw_owner_growth_campaigns_m03')]

from accounts.sponsorship_m05 import manage as sponsorship_manage
urlpatterns += [path('control/sponsorship/',sponsorship_manage,name='cw_owner_sponsorship_m05')]

from cwic.task_control_m07 import dashboard as internal_tasks_m07
urlpatterns += [path('control/workers/tasks/',internal_tasks_m07,name='cw_internal_tasks_m07')]

# M09–M15 planning/appointment extension, not financial activation.
from accounts.business_views_m09 import control as business_control_m09, student_page as ambassador_page_m12
urlpatterns += [path('control/business/',business_control_m09,name='cw_owner_business_m09'),path('ambassadors/',ambassador_page_m12,name='cw_student_ambassador_m12')]

from accounts.dashboard_sync_m16 import owner_dashboard_page as owner_dashboard_m16_page, owner_dashboard_api as owner_dashboard_m16_api
urlpatterns += [path('control/financial-intelligence/', owner_dashboard_m16_page, name='cw_owner_dashboard_m16'), path('control/api/m16/dashboard/', owner_dashboard_m16_api, name='cw_owner_dashboard_api_m16')]

from accounts.reliability_views_m19 import reliability
urlpatterns += [path("control/reliability/",reliability,name="cw_owner_reliability_m19")]
from accounts.owner_r12 import control as owner_r12_control
from accounts.remote_m11_r12 import release_status
urlpatterns += [path("control/release-business/",owner_r12_control,name="cw_owner_r12"),path("api/v1/release/",release_status,name="cw_release_r12")]

urlpatterns += [path("legal/<slug:key>/",legal_views056.remote_legal,name="cw_remote_legal_r12")]

from accounts.policy_invalidation_m09_r33 import browser_revision
urlpatterns += [path('policy-revision/', browser_revision, name='cw_browser_policy_revision_m09')]

from accounts.legal_acceptance_m11_r35 import web as legal_acknowledge_r35
urlpatterns += [path('policies/acknowledge/',legal_acknowledge_r35,name='cw_legal_acknowledge_r35')]

from accounts.legal_acceptance_m11_r35 import registration_manifest
urlpatterns += [path('api/v1/registration-policies/',registration_manifest,name='cw_registration_policies_r35')]

from accounts.campaign_views_r64 import control as commercial_control_r64, portal as commercial_portal_r64, invoice as commercial_invoice_r65
urlpatterns += [path("control/commercial/",commercial_control_r64,name="cw_owner_commercial_r64"),path("commercial/",commercial_portal_r64,name="cw_commercial_portal_r64"),path("commercial/invoice/<slug:identity>/",commercial_invoice_r65,name="cw_commercial_invoice_r65")]

from accounts.merchant_directory_views_r69 import control as merchant_directory_r69
urlpatterns += [path('control/merchant-directory/',merchant_directory_r69,name='cw_owner_directory_r69')]

from accounts.group_d_views_r70 import control as group_d_control, merchant as group_d_merchant, proof_download as group_d_proof
urlpatterns += [path('control/campus-promotions/',group_d_control,name='cw_owner_d70'),path('commercial/merchant/',group_d_merchant,name='cw_merchant_d70'),path('control/campus-promotions/proof/<int:submission>/',group_d_proof,name='cw_d70_proof')]

from accounts.league_views_r105 import control as university_league_control_r105
urlpatterns += [path('control/university-league/',university_league_control_r105,name='cw_league_owner_r105')]

# Public association for the Android restore relying party (404 when not configured).
from cwic.restore_r109 import asset_links
urlpatterns += [path(".well-known/assetlinks.json", asset_links)]


from accounts.campaign_views_r64 import creative_preview as listing_preview_r163
urlpatterns += [path("commercial/creative/<slug:kind>/<slug:identity>/<slug:field>/",listing_preview_r163,name="cw_listing_preview_r163")]

from accounts.campaign_views_r64 import served_creative as listing_served_media_r163
urlpatterns += [path("commercial/served/<slug:token>/<slug:field>/",listing_served_media_r163,name="cw_listing_served_media_r163")]

from accounts.capacity_views_m27b import control as capacity_control_m27b
urlpatterns += [path("control/compute-placement/",capacity_control_m27b,name="cw_owner_capacity_m27b")]
