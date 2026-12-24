from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0078_community_ambassador_m48a')]
    operations=[
        migrations.RemoveConstraint(model_name='communityambassadormembershipm48a',name='m48a_community_state'),
        migrations.AddField(model_name='communityambassadormembershipm48a',name='revision',field=models.PositiveIntegerField(default=1)),
        migrations.AddField(model_name='communityambassadormembershipm48a',name='role',field=models.CharField(blank=True,default='',max_length=16)),
        migrations.AddField(model_name='communityambassadormembershipm48a',name='role_scope',field=models.CharField(blank=True,default='',max_length=12)),
        migrations.AddConstraint(model_name='communityambassadormembershipm48a',constraint=models.CheckConstraint(condition=models.Q(state__in=['active','withdrawn','suspended','alumni']),name='m48a_community_state')),
        migrations.AddConstraint(model_name='communityambassadormembershipm48a',constraint=models.CheckConstraint(condition=models.Q(role='',role_scope='')|models.Q(state='active',role__in=['lead','growth','media','partnerships','community'],role_scope__in=['campus','department']),name='m48a_community_role_valid')),
        migrations.AddConstraint(model_name='communityambassadormembershipm48a',constraint=models.UniqueConstraint(fields=['cohort','role'],condition=models.Q(state='active',role_scope='campus'),name='m48a_campus_role_unique')),
        migrations.AddConstraint(model_name='communityambassadormembershipm48a',constraint=models.UniqueConstraint(fields=['cohort','academic_unit','role'],condition=models.Q(state='active',role_scope='department'),name='m48a_dept_role_unique')),
        migrations.CreateModel(name='CommunityTrainingProgressM48B',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('module',models.CharField(max_length=40)),('content_sha256',models.CharField(max_length=64)),('attempts',models.PositiveIntegerField(default=0)),('last_score',models.PositiveSmallIntegerField(default=0)),('completed_at',models.DateTimeField(blank=True,null=True)),('membership',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='training_progress',to='accounts.communityambassadormembershipm48a'))],
            options={'constraints':[models.UniqueConstraint(fields=['membership','module','content_sha256'],name='m48b_training_version_unique'),models.CheckConstraint(condition=models.Q(last_score__lte=3),name='m48b_training_score_bound')]})]
