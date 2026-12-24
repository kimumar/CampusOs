"""Server-side Brevo transactional email. API keys never reach Flutter."""
import json
import os
from contextlib import contextmanager, ExitStack
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from django.core.mail import send_mail
from django.core.exceptions import ImproperlyConfigured

@contextmanager
def essential_mail_slot():
    """Keep essential email available without tying up every web process.
    No optional-budget gate, no new provider, no waiting for a busy lane.
    """
    from django.db import connection
    from cwic.worker_lock_m07 import file_cycle_lock
    from pathlib import Path
    if connection.vendor=='sqlite':
        name=str(connection.settings_dict['NAME'])
        if name==':memory:' or name.startswith('file:'):raise RuntimeError('External mail not available with ephemeral database')
        with ExitStack() as stack:
            if not any(stack.enter_context(file_cycle_lock(str(Path(name).resolve())+'.cw_essential_mail_'+str(i)+'.lock')) for i in range(4)):
                raise RuntimeError('Email delivery busy; request a new code shortly.')
            yield
        return
    if connection.vendor!='postgresql':raise RuntimeError('Unsupported mail admission database')
    guard=connection.copy(alias='cw_essential_mail_r113')
    try:
        with guard.cursor() as cursor:
            held=False
            for lane in range(56013300,56013304):
                cursor.execute('SELECT pg_try_advisory_lock(%s)',[lane])
                if cursor.fetchone()[0]:held=True;break
        if not held:raise RuntimeError('Email delivery busy; request a new code shortly.')
        yield
    finally:guard.close()


def send_message(email, subject, body):
    sender = os.environ.get("BREVO_SENDER_EMAIL", "campusos.official.ng@gmail.com")
    key = os.environ.get("BREVO_API_KEY", "").strip()
    if not key:
        # Local tests and development only. Production must configure Brevo.
        from django.conf import settings
        if not settings.DEBUG and not os.environ.get('CAMPUSOS_TEST_EMAIL_FALLBACK'):
            raise ImproperlyConfigured('BREVO_API_KEY is required for verification email delivery.')
        if send_mail(subject, body, sender, [email], fail_silently=False)!=1:
            raise RuntimeError("Email backend did not accept the message.")
        return
    payload = {"sender":{"name":"Campus Walk","email":sender},
               "to":[{"email":email}],"subject":subject,
               "textContent":body}
    req = Request("https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                  headers={"api-key":key,"Content-Type":"application/json","accept":"application/json"},method="POST")
    try:
        with essential_mail_slot():
            # No email address, subject, body or token in the durable usage log.
            # Record before transport so uncertain requests remain counted.
            from campus_gigs.models import MaintenanceRun
            from django.utils import timezone
            from django.db import transaction
            if not transaction.get_autocommit():raise RuntimeError('Mail delivery requires committed account changes')
            attempt=MaintenanceRun.objects.create(task='essential_mail_r113',details={'provider':'brevo'})
            try:
                with urlopen(req, timeout=5) as response:
                    if response.status not in (200,201,202):raise RuntimeError('Brevo did not accept the email.')
            except BaseException:
                MaintenanceRun.objects.filter(pk=attempt.pk).update(status='uncertain',finished_at=timezone.now());raise
            else:MaintenanceRun.objects.filter(pk=attempt.pk).update(status='success',finished_at=timezone.now())
    except (HTTPError,URLError) as exc:
        raise RuntimeError('Verification email could not be delivered. Check Brevo sender and API configuration.') from exc

def send_code(email, code):
    from .auth_input_r106 import verification_code_value
    if not verification_code_value(code):raise ValueError("Invalid verification code")
    send_message(email, "Your Campus Walk verification code",
                 f"Your Campus Walk verification code is {code}. It expires in 10 minutes. If you did not request this, ignore this email.")
