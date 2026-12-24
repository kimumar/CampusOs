from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('cwic','0049_subscription_nonbank_clearing_r78')]
    operations=[
        migrations.AddIndex(model_name='representativegrant',index=models.Index(fields=['active','expires_at','id'],name='cwic_rep_exp_r98')),
        migrations.AddIndex(model_name='opportunity',index=models.Index(fields=['published','deadline','id'],name='cwic_opp_exp_r98')),
        migrations.AddIndex(model_name='circlesession',index=models.Index(fields=['closed','ends_at','id'],name='cwic_sess_exp_r98')),
        migrations.AddIndex(model_name='publishinggrant',index=models.Index(fields=['active','expires_at','id'],name='cwic_pub_exp_r98')),
    ]
