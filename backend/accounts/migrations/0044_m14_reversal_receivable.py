from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0043_m13_m14_reward_ledger'),
    ]

    operations = [
        migrations.AddField(
            model_name='rewardledgerreversalm14',
            name='receivable_kobo',
            field=models.PositiveBigIntegerField(default=0),
        ),
    ]