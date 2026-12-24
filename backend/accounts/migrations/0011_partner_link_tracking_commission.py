from django.db import migrations, models
import django.db.models.deletion


def set_default_quarterly_commission(apps, schema_editor):
    Config = apps.get_model("accounts", "CampusBusinessSettings")
    # Preserve owner custom values; only lift old platform default.
    Config.objects.filter(default_referral_quarterly_commission_ngn=500).update(
        default_referral_quarterly_commission_ngn=600)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0010_three_period_referral_ledger")]
    operations = [
        migrations.AlterField(model_name="referralpartner", name="code", field=models.CharField(max_length=24, unique=True, blank=True)),
        migrations.CreateModel(name="ReferralLinkVisit", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("visitor_hash", models.CharField(max_length=64)),
            ("code_used", models.CharField(max_length=24)),
            ("first_seen", models.DateTimeField(auto_now_add=True)),
            ("partner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="link_visits", to="accounts.referralpartner")),
        ], options={"indexes": [models.Index(fields=["partner", "first_seen"], name="cw_partner_visit_date")],
                    "constraints": [models.UniqueConstraint(fields=("partner", "visitor_hash"), name="cw_unique_partner_visitor")]}),
        migrations.RemoveConstraint(model_name="referralreward", name="accounts_one_reward_per_period"),
        migrations.AlterField(model_name="campusbusinesssettings", name="default_referral_quarterly_commission_ngn",
                              field=models.PositiveIntegerField(default=600, verbose_name="Default quarterly referral reward (₦)")),
        migrations.RunPython(set_default_quarterly_commission, migrations.RunPython.noop),
    ]
