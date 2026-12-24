from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def update_unchanged_defaults(apps, schema_editor):
    Config = apps.get_model("accounts", "CampusBusinessSettings")
    for row in Config.objects.all():
        changes = {}
        for field, old_values, new in (
            ("monthly_price_ngn", (700, 800), 1000),
            ("quarterly_price_ngn", (2000, 2100), 2700),
            ("default_referral_commission_ngn", (200, 300), 300),
            ("default_referral_quarterly_commission_ngn", (450, 500), 500),
        ):
            if getattr(row, field) in old_values:
                changes[field] = new
        if changes:
            Config.objects.filter(pk=row.pk).update(**changes)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0009_referral_plan_rates_and_student_codes")]
    operations = [
        migrations.AlterModelOptions(name="referralreward", options={"ordering": ["-created_at"]}),
        migrations.AlterField(model_name="subscriptionpayment", name="plan", field=models.CharField(choices=[("monthly", "Monthly ₦1,000"), ("quarterly", "Quarterly ₦2,700")], max_length=16)),
        migrations.AlterField(model_name="referralreward", name="user", field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referral_rewards", to=settings.AUTH_USER_MODEL)),
        migrations.AddField(model_name="referralreward", name="period_index", field=models.PositiveSmallIntegerField(default=1, help_text="1, 2, or 3 qualifying paid period")),
        migrations.AddField(model_name="referralreward", name="payout_reference", field=models.CharField(max_length=120, blank=True)),
        migrations.AddField(model_name="referralreward", name="paid_at", field=models.DateTimeField(null=True, blank=True)),
        migrations.AddConstraint(model_name="referralreward", constraint=models.UniqueConstraint(fields=("user", "period_index"), name="accounts_one_reward_per_period")),
        migrations.AlterField(model_name="campusbusinesssettings", name="monthly_price_ngn", field=models.PositiveIntegerField(default=1000)),
        migrations.AlterField(model_name="campusbusinesssettings", name="quarterly_price_ngn", field=models.PositiveIntegerField(default=2700)),
        migrations.AlterField(model_name="campusbusinesssettings", name="default_referral_commission_ngn", field=models.PositiveIntegerField(default=300, verbose_name="Default monthly referral reward (₦)")),
        migrations.AlterField(model_name="campusbusinesssettings", name="default_referral_quarterly_commission_ngn", field=models.PositiveIntegerField(default=500, verbose_name="Default quarterly referral reward (₦)")),
        migrations.RunPython(update_unchanged_defaults, migrations.RunPython.noop),
    ]
