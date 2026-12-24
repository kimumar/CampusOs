from django.db import migrations,models
from django.db.models import Q
class Migration(migrations.Migration):
    dependencies=[('cwic','0054_opportunity_owner_block_r137')]
    operations=[migrations.CreateModel(name='CareerAISelectionR139',fields=[('slot',models.PositiveSmallIntegerField(primary_key=True,serialize=False)),('key',models.CharField(max_length=64)),('outcome',models.CharField(max_length=8)),('start',models.PositiveSmallIntegerField(default=0)),('length',models.PositiveSmallIntegerField(default=0)),('expires_at',models.DateTimeField())],options={'constraints':[models.CheckConstraint(condition=Q(slot__lt=256,start__lte=3200,length__lte=360,outcome__in=['selected','none','retry']),name='cwic_career_ai_r139_bounds')]})]
