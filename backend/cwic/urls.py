from django.urls import path
from . import views
urlpatterns=[path('notices/',views.notices),path('connect/',views.announcements),path('circles/',views.circles),path('circles/<int:pk>/membership/',views.circle_membership),path('opportunities/',views.opportunities),path('worklife/',views.worklife)]
from . import collaboration
urlpatterns += [path('circles/<int:pk>/posts/',collaboration.posts),path('circles/<int:pk>/sessions/',collaboration.sessions),path('circles/<int:pk>/sessions/<int:sid>/complete/',collaboration.completion),path('circles/<int:pk>/posts/<int:pid>/report/',collaboration.report_post),path('circles/<int:pk>/posts/<int:pid>/block/',collaboration.block),path('connect/<int:pid>/report/',collaboration.report_notice),path('policies/',collaboration.policies)]

urlpatterns += [path('connect/grants/',views.publishing_grants)]
from . import community052
urlpatterns += [path('circles/<int:pk>/invite/',community052.invite),path('circles/join-invite/',community052.join_invite),path('opportunities/applications/',community052.applications)]
from .notification053 import inbox
urlpatterns += [path('inbox/',inbox)]

from .push054 import registration
urlpatterns += [path('push/registration/',registration)]

urlpatterns += [path('circles/<int:pk>/sessions/<int:sid>/',collaboration.session_detail)]

from .governance054 import requests_view
urlpatterns += [path('privacy/requests/',requests_view)]

from .connect_preview055 import import_preview
urlpatterns += [path("connect/<int:pk>/import-preview/",import_preview)]

from .objectives055 import objectives
urlpatterns += [path("circles/<int:pk>/objectives/",objectives)]

from . import completion055
urlpatterns += [path('notifications/preferences/',completion055.notification_preferences),path('opportunities/<int:pk>/detail/',views.opportunity_detail_r86),
    path('opportunities/<int:pk>/match/',completion055.opportunity_match),path('circles/<int:pk>/personal-progress/',completion055.personal_progress)]
from .privacy_export055 import export_view
urlpatterns += [path('privacy/export/',export_view)]

from . import ecosystem055n
urlpatterns += [path('search/',ecosystem055n.search),path('opportunities/recommendations/',ecosystem055n.recommendations),path('worklife/context/',ecosystem055n.contextual_tools)]

from .consent055n import consents
urlpatterns += [path('privacy/consents/',consents)]

from . import community055n
urlpatterns += [path('connect/claim-invitation/',community055n.claim),path('circles/<int:pk>/mentorship/',community055n.mentorship)]

from . import student056
urlpatterns += [path('connect/registry/',student056.registry),path('circles/recommendations/',student056.recommended_circles)]
urlpatterns += [path('circles/<int:pk>/mentorship/<int:mid>/milestones/',community055n.milestones056)]

from .insights056 import daily_insights
urlpatterns += [path('notifications/insights/',daily_insights)]

from .membership_request056y import membership
urlpatterns += [path('connect/membership/',membership)]

from .class_invite_views_r182 import class_group
urlpatterns += [path('connect/class-group/',class_group)]

urlpatterns += [path("circles/<int:pk>/posts/<int:pid>/material-preview/",collaboration.material_preview)]
