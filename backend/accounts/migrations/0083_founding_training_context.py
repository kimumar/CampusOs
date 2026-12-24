from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[('accounts','0082_community_outreach_event')]
    operations=[
      migrations.AlterField(model_name='communitytrainingprogressm48b',name='membership',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.CASCADE,related_name='training_progress',to='accounts.communityambassadormembershipm48a')),
      migrations.AddField(model_name='communitytrainingprogressm48b',name='appointment',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,related_name='training_progress',to='accounts.ambassadorappointmentm12')),
      migrations.AddConstraint(model_name='communitytrainingprogressm48b',constraint=models.UniqueConstraint(fields=['appointment','module','content_sha256'],name='m48b_founding_training_version')),
      migrations.AddConstraint(model_name='communitytrainingprogressm48b',constraint=models.CheckConstraint(condition=(models.Q(membership__isnull=False,appointment__isnull=True)|models.Q(membership__isnull=True,appointment__isnull=False)),name='m48b_training_one_context')),
    ]
