from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('accounts','0085_university_monthly_profit_r349')]
    operations = [
        migrations.AddField(model_name='sponsorshipagreementm05', name='grouped_funding', field=models.BooleanField(default=False)),
        migrations.AlterField(model_name='sponsorshipagreementm05', name='movement', field=models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.PROTECT,to='cwic.bankmovement055m')),
        migrations.AddConstraint(model_name='sponsorshipagreementm05',constraint=models.UniqueConstraint(fields=('movement',), condition=models.Q(grouped_funding=False),name='r351_sponsor_legacy_movement_once')),
        migrations.AddConstraint(model_name='sponsorshipagreementm05',constraint=models.CheckConstraint(condition=models.Q(grouped_funding=False)|models.Q(movement__isnull=False),name='r351_sponsor_grouped_has_movement')),
    ]
