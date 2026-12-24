import os
from itertools import islice
from django.core.management.base import BaseCommand,CommandError
from django.contrib.auth import get_user_model
from django.conf import settings
from django.db.models import Q
from accounts.models import CampusBusinessSettings
from accounts.subscription055i import values
from cwic.subscription_rules055i import APPROVED

class Command(BaseCommand):
    help='Read-only subscription rollout audit, including historic trial identity coverage. No credentials or student identifiers printed.'
    def handle(self,*args,**options):
        config=CampusBusinessSettings.objects.filter(pk=1).first()
        if not config:raise CommandError('Business configuration not initialized')
        self.stdout.write('Approved policy matches: '+str(values(config)==APPROVED))
        if not getattr(settings,'CW_TRIAL_IDENTITY_ENABLED',False):raise CommandError('Trial identity policy is not enabled in this audit environment')
        from cwic.models import TrialIdentity,ExternalIdentity
        from cwic.trial_rules055e import trial_keys,identity_digest
        keys=trial_keys(os.environ)
        users=get_user_model().objects.filter(email_verified=True).filter(Q(trial_started_at__isnull=False)|Q(trial_expires_at__isnull=False)).order_by('pk').values_list('pk','email').iterator(chunk_size=200)
        total=missing=0
        while True:
            batch=list(islice(users,200))
            if not batch:break
            subjects={uid:[('email',email)] for uid,email in batch}
            for uid,provider,subject in ExternalIdentity.objects.filter(user_id__in=list(subjects)).values_list('user_id','provider','subject'):subjects[uid].append((provider,subject))
            digests={identity_digest(key,kind,value) for identities in subjects.values() for kind,value in identities for key in keys}
            ordered=sorted(digests)
            present=set()
            for start in range(0,len(ordered),500):present.update(TrialIdentity.objects.filter(digest__in=ordered[start:start+500]).values_list('digest',flat=True))
            missing+=len(digests-present);total+=len(batch)
        self.stdout.write(f'Historical trial accounts checked: {total}; missing identity fingerprints: {missing}')
        if missing:raise CommandError('Backfill historical trial records and repeat audit before strict rollout')
        self.stdout.write('Historical identity coverage audit passed. Native and runtime validation still required.')
