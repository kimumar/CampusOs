from django.conf import settings
from django.db import migrations,models
from django.db.models import F
import django.db.models.deletion


def backfill(apps,schema_editor):
    # Historical timestamps are device supplied; primary keys establish a stable
    # initial ordering. The first writer initializes its clock from the max.
    apps.get_model('accounts','AcademicRecord').objects.using(schema_editor.connection.alias).update(server_revision=F('pk'))

class Migration(migrations.Migration):
    dependencies=[('accounts','0060_infra_reservation_r97')]
    operations=[
        migrations.AddField(model_name='academicrecord',name='server_revision',field=models.PositiveBigIntegerField(default=0)),
        migrations.AddField(model_name='academicrecord',name='sync_managed',field=models.BooleanField(default=False)),
        migrations.CreateModel(name='AcademicSyncClockR98',fields=[('user',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,primary_key=True,related_name='+',serialize=False,to=settings.AUTH_USER_MODEL)),('revision',models.PositiveBigIntegerField(default=0))]),
        migrations.RunPython(backfill,migrations.RunPython.noop),
        migrations.AddIndex(model_name='academicrecord',index=models.Index(fields=['user','server_revision'],name='academic_delta_r98_idx')),
    ]
