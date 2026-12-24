"""Record owner-attested cost evidence from provider consoles/invoices; no payment."""
import json
from django.core.management.base import BaseCommand,CommandError
from accounts.models import StudentUser
from accounts.infra_budget_r96 import current_budget,observe_budget,observe_provider,OWNER
from accounts.provider_credit_rules_r94 import CAPS
from accounts.infra_reservation_r97 import reserve_obligation,settle_obligation


class Command(BaseCommand):
    help='Inspect or attest current infrastructure and provider limits. Never creates a payment or new allowance.'
    def add_arguments(self,p):
        p.add_argument('action',choices=['status','budget','provider','reserve','settle'])
        p.add_argument('--owner-email');p.add_argument('--evidence')
        for field in ('actual','committed','reserved','projected'):
            p.add_argument('--'+field+'-kobo',type=int)
        p.add_argument('--provider',choices=sorted(CAPS));p.add_argument('--remaining',type=int)
        p.add_argument('--hard-cap-confirmed',action='store_true')
        p.add_argument('--confirm-evidence',action='store_true')
        p.add_argument('--existing-approved-obligation',action='store_true')
        p.add_argument('--ledger-overlap-kobo',type=int,default=0)
        p.add_argument('--matched-settlement-key',action='append',default=[])
        p.add_argument('--key');p.add_argument('--amount-kobo',type=int);p.add_argument('--purpose')
    def handle(self,*args,**o):
        if o['action']=='status':
            self.stdout.write(json.dumps(current_budget(),indent=2));return
        if not o['owner_email'] or not o['confirm_evidence']:
            raise CommandError('Explicit owner identity and evidence confirmation required')
        owner=StudentUser.objects.filter(email__iexact=o['owner_email'],**OWNER).first()
        if not owner:raise CommandError('Verified active owner required')
        try:
            if o['action']=='budget':
                row=observe_budget(owner,actual=o['actual_kobo'],committed=o['committed_kobo'],
                    reserved=o['reserved_kobo'],projected=o['projected_kobo'],evidence=o['evidence'],ledger_overlap=o['ledger_overlap_kobo'],matched_keys=o['matched_settlement_key'])
            elif o['action']=='reserve':
                if not o['existing_approved_obligation']:raise ValueError('Existing separately approved obligation required; no new spending approved')
                row=reserve_obligation(owner,key=o['key'],amount=o['amount_kobo'],purpose=o['purpose'],evidence=o['evidence'])
            elif o['action']=='settle':
                row=settle_obligation(owner,key=o['key'],amount=o['amount_kobo'],evidence=o['evidence'])
            else:
                row=observe_provider(owner,provider=o['provider'],remaining=o['remaining'],
                    hard_cap=o['hard_cap_confirmed'],evidence=o['evidence'])
        except ValueError as exc:raise CommandError(str(exc)) from exc
        self.stdout.write('Owner-attested evidence recorded: '+str(row.pk)+'. Independent acceptance still required.')
