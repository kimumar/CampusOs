from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0077_m51a_opay_reward_evidence'),('cwic','0060_inference_queue_m35a')]
    operations=[
        migrations.CreateModel(name='CommunityAmbassadorCohortM48A',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('region',models.CharField(max_length=100)),('capacity',models.PositiveIntegerField()),('enabled',models.BooleanField(default=False)),('revision',models.PositiveIntegerField(default=1)),('updated_at',models.DateTimeField(auto_now=True)),
            ('university',models.OneToOneField(on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.university')),('changed_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL))],
            options={'constraints':[models.CheckConstraint(condition=models.Q(capacity__gte=1,capacity__lte=10000),name='m48a_community_cap')]}),
        migrations.CreateModel(name='CommunityAmbassadorMembershipM48A',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('consent_version',models.CharField(max_length=40)),('consent_sha256',models.CharField(max_length=64)),('consent_text',models.TextField()),('state',models.CharField(default='active',max_length=12)),('joined_at',models.DateTimeField(auto_now_add=True)),('ended_at',models.DateTimeField(blank=True,null=True)),
            ('user',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='+',to=settings.AUTH_USER_MODEL)),('cohort',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='memberships',to='accounts.communityambassadorcohortm48a')),('academic_unit',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='+',to='cwic.academicunit'))],
            options={'constraints':[models.CheckConstraint(condition=models.Q(state__in=['active','withdrawn','suspended']),name='m48a_community_state'),models.UniqueConstraint(fields=['user'],condition=models.Q(state__in=['active','suspended']),name='m48a_one_open_community')],'indexes':[models.Index(fields=['cohort','state'],name='m48a_community_state_idx')]})]
