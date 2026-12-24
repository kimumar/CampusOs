from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0034_m12_applications')]
    operations=[
        migrations.AddField(model_name='studentuser',name='ambassador_until',field=models.DateTimeField(null=True,blank=True,editable=False)),
        migrations.AddField(model_name='ambassadorappointmentm12',name='activated_at',field=models.DateTimeField(null=True,blank=True)),
        migrations.AddField(model_name='ambassadorappointmentm12',name='service_until',field=models.DateTimeField(null=True,blank=True)),
        migrations.AddField(model_name='ambassadorappointmentm12',name='policy',field=models.ForeignKey(null=True,blank=True,on_delete=d.PROTECT,related_name='+',to='accounts.businesspolicym09')),
        migrations.RemoveConstraint(model_name='ambassadorappointmentm12',name='m12_known_state'),
        migrations.RemoveConstraint(model_name='ambassadorappointmentm12',name='m12_one_open_user'),
        migrations.RemoveConstraint(model_name='ambassadorappointmentm12',name='m12_one_open_slot'),
        migrations.AddConstraint(model_name='ambassadorappointmentm12',constraint=models.CheckConstraint(condition=models.Q(state__in=['invited','accepted','active','suspended','ended']),name='m12_known_state')),
        migrations.AddConstraint(model_name='ambassadorappointmentm12',constraint=models.UniqueConstraint(fields=['user'],condition=models.Q(state__in=['invited','accepted','active','suspended']),name='m12_one_open_user')),
        migrations.AddConstraint(model_name='ambassadorappointmentm12',constraint=models.UniqueConstraint(fields=['university','cohort','role'],condition=models.Q(state__in=['invited','accepted','active','suspended']),name='m12_one_open_slot')),
    ]
