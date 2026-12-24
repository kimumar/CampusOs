"""Independent paid opportunity API; other optional CWIC routes remain unmounted."""
from django.urls import path
from . import views, community052, completion055, ecosystem055n
urlpatterns = [
    path('opportunities/', views.opportunities),
    path('opportunities/applications/', community052.applications),
    path('opportunities/<int:pk>/detail/',views.opportunity_detail_r86),
    path('opportunities/<int:pk>/match/', completion055.opportunity_match),
    path('opportunities/recommendations/', ecosystem055n.recommendations),
]
