from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('accounts','0083_founding_training_context')]
    operations=[
        migrations.RemoveConstraint(model_name='communitytrainingcredentialm48b',name='m48b_one_current_appointment_credential'),
        migrations.AddConstraint(model_name='communitytrainingcredentialm48b',constraint=models.UniqueConstraint(fields=['appointment'],condition=models.Q(revoked_at__isnull=True,appointment__isnull=False,curriculum_version='AMB1-appointment-v1'),name='m48b_one_current_appointment_credential')),
        migrations.AddConstraint(model_name='communitytrainingcredentialm48b',constraint=models.UniqueConstraint(fields=['appointment','curriculum_sha256'],condition=models.Q(revoked_at__isnull=True,appointment__isnull=False)&~models.Q(curriculum_version='AMB1-appointment-v1'),name='m48b_founding_training_credential')),
    ]
