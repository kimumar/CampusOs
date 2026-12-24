from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0060_inference_queue_m35a')]
    operations=[migrations.CreateModel(name='ClassDelegateR351',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('membership_revision',models.DateTimeField()),('invite_expires_at',models.DateTimeField()),
        ('accepted_at',models.DateTimeField(blank=True,null=True)),('revoked_at',models.DateTimeField(blank=True,null=True)),
        ('announcements',models.BooleanField(default=False)),('invitations',models.BooleanField(default=False)),
        ('created_at',models.DateTimeField(auto_now_add=True)),
        ('grant',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='class_delegate_r351',to='cwic.publishinggrant')),
        ('principal_grant',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='class_delegations_r351',to='cwic.publishinggrant')),
        ('target_membership',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,to='cwic.academicmembership')),
    ],options={'indexes':[models.Index(fields=['principal_grant','revoked_at','invite_expires_at'],name='cwic_delegate351_slots')],'constraints':[
        models.CheckConstraint(condition=models.Q(announcements=True)|models.Q(invitations=True),name='cwic_delegate351_permission'),
        models.CheckConstraint(condition=~models.Q(grant=models.F('principal_grant')),name='cwic_delegate351_distinct'),
    ]})]
