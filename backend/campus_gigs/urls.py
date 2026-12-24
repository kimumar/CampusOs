from django.urls import path
from . import views, ai_platform_views, views036

urlpatterns = [
    path("ai-platforms/", ai_platform_views.platforms),
    path("access/", views.access),
    path("preference/", views.preference),
    path("jobs/", views.jobs),
    path("jobs/<int:pk>/", views.detail),
    path("jobs/<int:pk>/promotion-click/", views.promotion_click),
    path("jobs/<int:pk>/report/", views.report_job),
    path("jobs/<int:pk>/saved/", views036.saved),
]

from .application055k import application,applications
urlpatterns += [path('jobs/<int:pk>/application/',application),path('applications/',applications)]
