from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts','0069_m26a_business_acquisition_commissions'), ('cwic','0055_career_ai_cache_r139')]
    operations = [migrations.AddField(model_name='studentprofile', name='selected_university', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='self_selected_profiles', to='cwic.university'))]
