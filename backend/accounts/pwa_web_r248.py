"""Public, account-independent PWA assets for the existing student workspace.
No session lookup, new identity, private cache, database query or worker process.
"""
from pathlib import Path
from django.http import HttpResponse, JsonResponse, HttpResponseNotFound
from django.views.decorators.http import require_safe

ASSETS = Path(__file__).resolve().parent / "static" / "accounts"
BASE = "/app/pwa/r248/"
FILES = {
    "offline.html": ("pwa_offline_r248.html", "text/html; charset=utf-8"),
    "shell.css": ("student_web_r133.css", "text/css; charset=utf-8"),
    "icon-192.png": ("pwa_icon_192_r248.png", "image/png"),
    "icon-512.png": ("pwa_icon_512_r248.png", "image/png"),
}

def _public(response, *, worker=False):
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["Content-Security-Policy"] = "default-src 'none'; style-src 'self'; img-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
    response["X-CW-Public-Shell"] = "r248"
    # All endpoints are fixed public bytes, but updates should not rely on stale HTTP caches.
    response["Cache-Control"] = "no-cache, max-age=0"
    if worker:
        response["Service-Worker-Allowed"] = "/app/"
    return response

@require_safe
def manifest(request):
    return _public(JsonResponse({
        "id": "/app/", "name": "Campus Walk", "short_name": "Campus Walk",
        "description": "Your Walkway to Success", "lang": "en", "start_url": "/app/",
        "scope": "/app/", "display": "standalone", "background_color": "#100a23",
        "theme_color": "#21143d", "icons": [
            {"src": BASE + "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": BASE + "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        ],
    }, content_type="application/manifest+json"))

@require_safe
def worker(request):
    return _public(HttpResponse((ASSETS / "pwa_worker_r248.js").read_bytes(), content_type="application/javascript; charset=utf-8"), worker=True)

@require_safe
def asset(request, name):
    spec = FILES.get(name)
    if spec is None:
        return HttpResponseNotFound()
    filename, content_type = spec
    path = ASSETS / filename
    if path.stat().st_size > 512 * 1024:
        return HttpResponseNotFound()
    return _public(HttpResponse(path.read_bytes(), content_type=content_type))
