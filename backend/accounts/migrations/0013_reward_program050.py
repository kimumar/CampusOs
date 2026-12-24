from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0012_subscription_email_preferences')]
    operations=[
        migrations.AddField(model_name='referralpartner',name='reward_program',field=models.CharField(max_length=16,choices=[('inherit','Use default'),('former','Former programme'),('extended6','Six-month programme')],default='inherit')),
        migrations.AddField(model_name='referralattribution',name='reward_program',field=models.CharField(max_length=16,choices=[('former','Former programme'),('extended6','Six-month programme')],default='former',editable=False)),
        migrations.AddField(model_name='campusbusinesssettings',name='default_reward_program',field=models.CharField(max_length=16,choices=[('former','Former programme'),('extended6','Six-month programme')],default='former')),
        migrations.AddField(model_name='subscriptionpayment',name='quoted_amount_ngn',field=models.PositiveIntegerField(null=True,blank=True,editable=False)),
        migrations.AddField(model_name='subscriptionpayment',name='service_starts_at',field=models.DateTimeField(null=True,blank=True,editable=False)),
        migrations.AddField(model_name='subscriptionpayment',name='service_ends_at',field=models.DateTimeField(null=True,blank=True,editable=False)),
        migrations.AlterField(model_name='referralreward',name='amount_ngn',field=models.DecimalField(max_digits=12,decimal_places=2,default=200)),
    ]
