from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion


class Migration(migrations.Migration):
    dependencies = [('accounts','0029_m02_institutional_questions')]
    operations = [
        migrations.CreateModel(name='GrowthEnrollmentM03', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('user',models.ForeignKey(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
            ('kind',models.CharField(max_length=16)),('start_day',models.DateField()),('end_day',models.DateField()),('created_at',models.DateTimeField(auto_now_add=True)),
        ],options={'constraints':[models.UniqueConstraint(fields=['user','kind','start_day'],name='m03_goal_one_start_day'),models.CheckConstraint(condition=models.Q(end_day__gte=models.F('start_day')),name='m03_goal_valid_window'),models.CheckConstraint(condition=models.Q(kind__in=['consistency','comeback','hours']),name='m03_goal_known_kind')]}),
        migrations.CreateModel(name='GrowthFocusM03', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('user',models.ForeignKey(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
            ('started_at',models.DateTimeField()),('study_day',models.DateField()),('finished_at',models.DateTimeField(null=True,blank=True)),('state',models.CharField(max_length=12,default='open')),('credited_minutes',models.PositiveSmallIntegerField(default=0)),
        ],options={'constraints':[models.UniqueConstraint(fields=['user'],condition=models.Q(state='open'),name='m03_one_open_focus'),models.CheckConstraint(condition=models.Q(state__in=['open','complete','cancelled']),name='m03_focus_known_state'),models.CheckConstraint(condition=models.Q(credited_minutes__in=[0,25]),name='m03_focus_fixed_credit')], 'indexes':[models.Index(fields=['user','study_day'],name='m03_focus_user_day')]}),
        migrations.CreateModel(name='GrowthConsentM03', fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('user',models.OneToOneField(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),
            ('opted_in',models.BooleanField(default=False)),('consent_changed_at',models.DateTimeField()),('last_activity_at',models.DateTimeField(null=True,blank=True)),('next_review_at',models.DateTimeField(db_index=True)),('prompt_code',models.CharField(max_length=24,blank=True,default='')),
        ]),
    ]
