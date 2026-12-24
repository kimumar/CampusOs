from django.db import migrations, models


def approved_price(apps, schema_editor):
    settings = apps.get_model('accounts', 'CampusBusinessSettings')
    db = schema_editor.connection.alias
    row = settings.objects.using(db).filter(pk=1).first()
    if row is None:
        return
    if row.monthly_intro_price_ngn != 300 or row.monthly_price_ngn not in (1000, 700):
        raise ValueError('Unexpected prior business price; owner review required')
    if row.monthly_price_ngn == 1000:
        settings.objects.using(db).filter(pk=1, monthly_price_ngn=1000).update(monthly_price_ngn=700)


class Migration(migrations.Migration):
    dependencies = [('accounts', '0048_m10_verified_renewal_price_snapshot')]
    operations = [
        migrations.AlterField(model_name='campusbusinesssettings', name='monthly_price_ngn', field=models.PositiveIntegerField(default=700)),
        # OfflineTransaction rollback restores the exact prior database. Do not guess
        # a reverse price for a database that already had 700 before migration.
        migrations.RunPython(approved_price, reverse_code=migrations.RunPython.noop),
    ]
