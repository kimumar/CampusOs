"""Synthetic disposable fixture; refuse use outside exact isolated CI environment."""
import json, os, sys
from pathlib import Path
if len(sys.argv)!=2:raise SystemExit('Temporary fixture directory required')
root=Path(sys.argv[1]).resolve(strict=True)
if os.environ.get('DJANGO_DEBUG')!='1' or os.environ.get('DJANGO_SECRET_KEY')!='synthetic-m19-ci-only' or os.environ.get('DATABASE_URL')!='sqlite:///'+str(root/'fixture.sqlite3') or os.environ.get('CW_TRUST_ENABLED')!='0':raise SystemExit('Refusing non-fixture settings')
import django
django.setup()
from django.db import connection
if connection.vendor!='sqlite' or Path(connection.settings_dict['NAME']).resolve()!=root/'fixture.sqlite3':raise SystemExit('Wrong database')
from accounts.models import StudentUser,StudentProfile,CampusBusinessSettings
from rest_framework_simplejwt.tokens import RefreshToken
CampusBusinessSettings.current()
tokens=[]
for i in range(30):
    u=StudentUser.objects.create_user(email=f'm19-fixture-{i}@example.invalid',email_verified=True)
    StudentProfile.objects.get_or_create(user=u)
    # Exact current published legal acknowledgements are needed only if policies exist.
    # Fixture GETs must not perform user acceptance or provider writes.
    tokens.append(str(RefreshToken.for_user(u).access_token))
fd=os.open(root/'tokens.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
with os.fdopen(fd,'w') as f:json.dump(tokens,f)
