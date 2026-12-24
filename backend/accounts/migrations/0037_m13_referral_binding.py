from django.db import migrations,models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0036_m13_evidence')]
    operations=[migrations.CreateModel(name='ReferralPolicyBindingM13',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('attribution',models.OneToOneField(on_delete=d.PROTECT,related_name='policy_binding_m13',to='accounts.studentreferralattribution')),
        ('appointment',models.ForeignKey(null=True,blank=True,on_delete=d.PROTECT,related_name='+',to='accounts.ambassadorappointmentm12')),
        ('policy',models.ForeignKey(null=True,blank=True,on_delete=d.PROTECT,related_name='+',to='accounts.businesspolicym09')),
        ('kind',models.CharField(max_length=12)),('configuration',models.JSONField()),('bound_at',models.DateTimeField())],options={'constraints':[models.CheckConstraint(condition=(models.Q(kind='ordinary',appointment__isnull=True,policy__isnull=True)|models.Q(kind='ambassador',appointment__isnull=False,policy__isnull=False)),name='m13_binding_identity')]})]
