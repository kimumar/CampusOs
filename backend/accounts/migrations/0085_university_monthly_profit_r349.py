from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0084_optional_training_records')]
    operations=[
        migrations.RemoveConstraint(model_name='rewardledgerentrym14',name='m14_reward_category'),
        migrations.AlterField(model_name='rewardledgerentrym14',name='category',field=models.CharField(max_length=24,choices=[
            ('personal_commission','Personal subscription commission'),('achievement_bonus','Annual achievement bonus'),
            ('campus_revenue','Monthly campus revenue share'),('commercial_commission','Commercial commission'),
            ('annual_profit_share','Annual founding profit share'),('university_month_profit','Monthly university eligible profit share')])),
        migrations.AddConstraint(model_name='rewardledgerentrym14',constraint=models.CheckConstraint(
            condition=models.Q(category__in=['personal_commission','achievement_bonus','campus_revenue','commercial_commission','annual_profit_share','university_month_profit']),name='m14_reward_category'))
    ]
