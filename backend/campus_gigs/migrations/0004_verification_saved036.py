from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
import django.utils.timezone
class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0003_nigeria_eligibility_status'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='JobVerification036',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('canonical_hash',models.CharField(max_length=64,unique=True)),
            ('fingerprint',models.CharField(db_index=True,max_length=64)),
            ('observed_at',models.DateTimeField(db_index=True,default=django.utils.timezone.now)),
            ('first_seen',models.DateTimeField(default=django.utils.timezone.now)),
            ('evidence',models.JSONField(default=dict)),
            ('job',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='verification036',to='campus_gigs.jobopportunity'))]),
        migrations.CreateModel(name='SavedJob036',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('created_at',models.DateTimeField(auto_now_add=True)),
            ('job',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='campus_gigs.jobopportunity')),
            ('user',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to=settings.AUTH_USER_MODEL))],options={'constraints':[models.UniqueConstraint(fields=('user','job'),name='gigs036_saved_unique')]})]
