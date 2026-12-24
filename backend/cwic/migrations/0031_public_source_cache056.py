from django.db import migrations,models
from django.db.models import Q

class Migration(migrations.Migration):
    dependencies=[('cwic','0030_mentorship_milestone056')]
    operations=[migrations.CreateModel(name='PublicSourceCache056',fields=[
        ('slot',models.PositiveSmallIntegerField(primary_key=True,serialize=False)),
        ('key',models.CharField(max_length=64)),('body',models.BinaryField(editable=False)),
        ('digest',models.CharField(max_length=64)),('etag',models.CharField(max_length=512,blank=True)),
        ('last_modified',models.CharField(max_length=512,blank=True)),('checked_at',models.DateTimeField())],
        options={'constraints':[models.CheckConstraint(condition=Q(slot__lt=32),name='cwic_public_cache056_slot_bound')]}),
        migrations.AddField(model_name='opportunitysource',name='feed_format',field=models.CharField(max_length=8,choices=[('feed','RSS/Atom'),('json','Canonical JSON')],default='feed'))]
