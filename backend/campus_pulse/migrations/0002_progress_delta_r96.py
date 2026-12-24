from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('campus_pulse','0001_initial'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.AddField(model_name='dailyprogress',name='revision_r96',field=models.PositiveBigIntegerField(default=0)),
        migrations.AddField(model_name='dailyprogress',name='deleted_r96',field=models.BooleanField(default=False)),
        migrations.AddField(model_name='dailyprogress',name='managed_r96',field=models.BooleanField(default=False)),
        migrations.AddIndex(model_name='dailyprogress',index=models.Index(fields=['user','revision_r96'],name='r96_pulse_delta_idx')),
        migrations.CreateModel(name='ProgressSequenceR96',fields=[
            ('user',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,primary_key=True,serialize=False,to=settings.AUTH_USER_MODEL)),
            ('sequence',models.PositiveBigIntegerField(default=0)),
        ]),
    ]
