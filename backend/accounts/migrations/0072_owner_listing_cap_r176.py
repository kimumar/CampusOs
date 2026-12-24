from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('accounts','0071_uad02_count_policy_r173')]
    operations=[migrations.RemoveConstraint(model_name='listingcommissionpolicym26a',name='m26a_listing_renewal_cap'),migrations.AddConstraint(model_name='listingcommissionpolicym26a',constraint=models.CheckConstraint(condition=models.Q(renewal_limit__lte=120),name='m26a_listing_renewal_cap'))]
