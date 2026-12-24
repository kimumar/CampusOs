from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0056_public_registry_r174')]
    operations=[migrations.AddField(model_name='opportunity',name='target_institutions',field=models.ManyToManyField(blank=True,related_name='targeted_opportunities_r174',to='cwic.university'))]
