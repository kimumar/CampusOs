from rest_framework.decorators import api_view, permission_classes
from .policy import HasGigsPremium,premium_eligible
from rest_framework.response import Response
from .ai_platforms import PLATFORMS


@api_view(["GET"])
@permission_classes([HasGigsPremium])
def platforms(request):
    # These are platform discovery links, not vetted individual job listings.
    # Never expose a platform as a verified/paid/Nigeria-eligible job automatically.
    if not premium_eligible(request.user):return Response(status=403)
    response=Response({"platforms": PLATFORMS, "vacancies_verified": False,
                     "notice": "Availability, compensation and Nigeria eligibility depend on each current opening. Read the official listing before applying."})
    response["Cache-Control"]="private, no-store";return response
