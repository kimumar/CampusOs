"""Opt-in manual renewal reminders; dry-run by default, never charge a card."""
from django.core.management.base import BaseCommand, CommandError
from cwic.worker_lock_m07 import guarded_cycle_command
from accounts.worker_run056y import checkpoint
from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q,F
from django.utils import timezone
from datetime import timedelta
from accounts.models import SubscriptionEmailPreference
from accounts.policy_runtime_m09 import pricing_disclosure
from accounts.renewal_rules056 import reminder_for_user, public_origin, reminder_purchase_ready


def kind_for(pref,now):
    from accounts.remote_m11_r12 import permits_notification
    if not permits_notification('subscription_reminder'):return None
    u=pref.user
    if not pref.opted_in or not u.is_active or not u.email_verified:return None
    if any(x and x>now-timedelta(hours=24) for x in (pref.last_attempt_at,pref.last_sent_at)):return None
    if not reminder_purchase_ready(u,pricing_disclosure()):return None
    return reminder_for_user(u,now)


@transaction.atomic
def claim(pk,now):
    # Lock preference only; no email delivery within database transaction.
    p=SubscriptionEmailPreference.objects.select_for_update().filter(pk=pk).first()
    if p is None:return None
    kind=kind_for(p,now)
    if not kind:return None
    if SubscriptionEmailPreference.objects.filter(pk=pk,opted_in=True,last_attempt_at=p.last_attempt_at,last_sent_at=p.last_sent_at).update(last_attempt_at=now,updated_at=now)!=1:return None
    p.last_attempt_at=now
    return p,kind


class Command(BaseCommand):
    help='Dry-run opt-in subscription reminders; --send explicitly enables delivery.'
    def add_arguments(self,parser):
        parser.add_argument('--send',action='store_true')
        parser.add_argument('--limit',type=int,default=100)
    def handle(self,*args,**opts):
        if opts['send']:return self._guarded(*args,**opts)
        return self._run(*args,**opts)
    @guarded_cycle_command
    def _guarded(self,*args,**opts):return self._run(*args,**opts)
    def _run(self,*args,**opts):
        now=timezone.now();sent=failed=attempted=0;limit=opts['limit']
        if not 1<=limit<=500:raise CommandError('Limit must be 1–500')
        if opts['send'] and settings.EMAIL_BACKEND.endswith(('console.EmailBackend','locmem.EmailBackend','dummy.EmailBackend')):
            raise CommandError('Configure a real email transport first.')
        base=public_origin(getattr(settings,'CAMPUS_WALK_PUBLIC_URL',''))
        if not base:raise CommandError('HTTPS public Campus Walk origin required.')
        cutoff=now-timedelta(hours=24)
        eligible=SubscriptionEmailPreference.objects.select_related('user').filter(opted_in=True,user__is_active=True,user__email_verified=True,user__complimentary_lifetime=False).filter(Q(user__complimentary_until__isnull=True)|Q(user__complimentary_until__lte=now)).filter(Q(user__paid_until__isnull=False)|Q(user__trial_expires_at__isnull=False)|Q(user__trial_started_at__isnull=False)).filter(Q(last_attempt_at__isnull=True)|Q(last_attempt_at__lte=cutoff)).filter(Q(last_sent_at__isnull=True)|Q(last_sent_at__lte=cutoff)).order_by(F('last_attempt_at').asc(nulls_first=True),'pk')
        for pref in eligible.iterator(chunk_size=200):
            kind=kind_for(pref,now)
            if not kind:continue
            if opts['send']:
                checkpoint()
                claimed=claim(pref.pk,now)
                if not claimed:continue
                pref,kind=claimed
            attempted+=1
            if opts['send']:
                user=pref.user
                # Recheck consent/account/plan at the delivery boundary. A concurrent unsubscribe
                # after this check cannot recall an email already handed to the transport.
                current=SubscriptionEmailPreference.objects.select_related('user').filter(pk=pref.pk,opted_in=True,last_attempt_at=now).first()
                if current and current.user.is_active and current.user.email_verified and reminder_for_user(current.user,timezone.now())==kind:
                    user=current.user
                    from accounts.commercial_m01 import intro_eligible
                    quote=pricing_disclosure()
                    from accounts.remote_m11_r12 import permits_notification
                    if not reminder_purchase_ready(user,quote) or not permits_notification('subscription_reminder'):
                        if attempted>=limit:break
                        continue
                    price_text='New purchases: '+quote['paragraphs'][0] if intro_eligible(user,policy={'intro_enabled':quote['intro_enabled']}) else f"New purchases: ₦{quote['monthly_ngn']:,} monthly."
                    from accounts.models import CommerceRenewalM01
                    if CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=False,state='active').exists():
                        price_text='An active renewal agreement is recorded. Review its verified terms and payment status; do not start a second checkout.'
                    else:
                        price_text+=' Existing recurring agreements retain their verified price; review your agreement before renewing.'
                    message={'upcoming':'Your Campus Walk subscription is due for renewal soon.','paid_expired':'Your Campus Walk subscription has expired.','trial_expired':'Your Campus Walk trial has ended.'}[kind]
                    token=signing.dumps(str(user.pk),salt='cw-subscription-emails')
                    content=f'{message}\n\n{price_text}\nSign in to review your subscription: {base}/join/login/\n\nStop these emails anytime: {base}/subscription/unsubscribe/{token}/'
                    checkpoint()
                    try:
                        from accounts.provider_credit_r94 import reserve
                        reserve('renewal_mail')
                        delivered=send_mail('A gentle reminder from Campus Walk',content,settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
                        if delivered!=1:raise RuntimeError('Delivery not confirmed')
                    except Exception as exc:
                        failed+=1;self.stderr.write(f'Delivery failed: {type(exc).__name__}')
                    else:
                        SubscriptionEmailPreference.objects.filter(pk=pref.pk,last_attempt_at=now).update(last_sent_at=timezone.now());sent+=1
            if attempted>=limit:break
        self.stdout.write(f'Attempted: {attempted}; sent: {sent}; failed: {failed}' if opts['send'] else f'Eligible (bounded dry run): {attempted}')
        if failed:raise CommandError('Some delivery attempts failed; cooldown remains in place.')
