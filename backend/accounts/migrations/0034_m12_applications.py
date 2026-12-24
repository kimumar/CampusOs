from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0033_m09_m15_foundation')]
    operations=[migrations.CreateModel(name='AmbassadorApplicationM12',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('user',models.OneToOneField(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('university',models.ForeignKey(on_delete=d.PROTECT,to='cwic.university')),
        ('preferred_role',models.CharField(max_length=16)),('motivation',models.TextField(max_length=2000)),
        ('state',models.CharField(default='submitted',max_length=16)),('score',models.PositiveSmallIntegerField(blank=True,null=True)),
        ('age_reviewed',models.BooleanField(default=False)),('review_note',models.CharField(blank=True,max_length=240)),
        ('reviewed_by',models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('created_at',models.DateTimeField(auto_now_add=True)),('reviewed_at',models.DateTimeField(blank=True,null=True))],options={'constraints':[
        models.CheckConstraint(condition=models.Q(preferred_role__in=['lead','growth','media','partnerships','community']),name='m12_application_role'),
        models.CheckConstraint(condition=models.Q(state__in=['submitted','shortlisted','reserve','selected','rejected','withdrawn']),name='m12_application_state'),
        models.CheckConstraint(condition=models.Q(score__isnull=True)|models.Q(score__lte=100),name='m12_application_score')]})]
