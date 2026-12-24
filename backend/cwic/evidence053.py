"""Bounded attachment vault. Store once by digest. Never execute or render uploaded bytes."""
import hashlib
from .models import FinanceAttachment

MAX_ATTACHMENT=1048576

def capture(actor,upload):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner authorization required')
    if not 0<upload.size<=MAX_ATTACHMENT:raise ValueError('Evidence file must be at most 1 MiB')
    raw=upload.read(MAX_ATTACHMENT+1)
    if len(raw)!=upload.size or len(raw)>MAX_ATTACHMENT:raise ValueError('Invalid attachment size')
    if raw.startswith(b'%PDF-'):ctype='application/pdf'
    elif raw.startswith(b'\x89PNG\r\n\x1a\n'):ctype='image/png'
    elif raw.startswith(b'\xff\xd8\xff'):ctype='image/jpeg'
    else:raise ValueError('Only PDF, PNG or JPEG evidence is accepted')
    digest=hashlib.sha256(raw).hexdigest()
    FinanceAttachment.objects.get_or_create(sha256=digest,defaults={'content':raw,'content_type':ctype,'size':len(raw),'uploaded_by':actor})
    return digest
