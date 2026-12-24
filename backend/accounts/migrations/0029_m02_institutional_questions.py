from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as deletion


class Migration(migrations.Migration):
    dependencies = [('accounts','0028_m01_unmatched_google'), ('cwic','0045_bootstrap_publisher_provenance056aa')]
    operations = [migrations.CreateModel(name='InstitutionalQuestionM02', fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('course',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.academiccourse')),
        ('topic',models.CharField(max_length=160)),('question',models.TextField(max_length=2000)),
        ('options',models.JSONField()),('correct_index',models.PositiveSmallIntegerField()),
        ('explanation',models.TextField(max_length=2000)),('source',models.CharField(max_length=500)),
        ('permission_evidence_sha256',models.CharField(max_length=64)),('permission_note',models.CharField(max_length=500)),
        ('state',models.CharField(max_length=12,default='draft',db_index=True)),
        ('created_by',models.ForeignKey(on_delete=deletion.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
        ('created_at',models.DateTimeField(auto_now_add=True)),
        ('reviewed_by',models.ForeignKey(on_delete=deletion.PROTECT,related_name='+',null=True,blank=True,to=settings.AUTH_USER_MODEL)),
        ('reviewed_at',models.DateTimeField(null=True,blank=True)),
    ],options={'constraints':[models.CheckConstraint(condition=models.Q(correct_index__lte=3),name='m02_question_answer_range'),models.CheckConstraint(condition=models.Q(state__in=['draft','published','revoked']),name='m02_question_state_valid')], 'indexes':[models.Index(fields=['course','state','id'],name='m02_question_feed')]}),
    migrations.CreateModel(name='InstitutionalQuestionEventM02',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('question',models.ForeignKey(on_delete=deletion.PROTECT,to='accounts.institutionalquestionm02')),
        ('actor',models.ForeignKey(on_delete=deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ('action',models.CharField(max_length=12)),('note',models.CharField(max_length=500)),('created_at',models.DateTimeField(auto_now_add=True)),
    ])]
