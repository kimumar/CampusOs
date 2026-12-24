from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('accounts','0080_community_training_credential')]
    operations=[
        migrations.AlterField(model_name='communitytrainingcredentialm48b',name='membership',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.CASCADE,related_name='training_credentials',to='accounts.communityambassadormembershipm48a')),
        migrations.AddField(model_name='communitytrainingcredentialm48b',name='appointment',field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.CASCADE,related_name='professional_credentials',to='accounts.ambassadorappointmentm12')),
        migrations.AddField(model_name='communitytrainingcredentialm48b',name='appointment_snapshot',field=models.JSONField(default=dict)),
        migrations.AddConstraint(model_name='communitytrainingcredentialm48b',constraint=models.UniqueConstraint(fields=['appointment'],condition=models.Q(revoked_at__isnull=True,appointment__isnull=False),name='m48b_one_current_appointment_credential')),
        migrations.AddConstraint(model_name='communitytrainingcredentialm48b',constraint=models.CheckConstraint(condition=models.Q(membership__isnull=False,appointment__isnull=True)|models.Q(membership__isnull=True,appointment__isnull=False),name='m48b_exact_credential_subject')),
    ]
