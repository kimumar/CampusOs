from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0009_legacy_fence_r98'),('cwic','0056_public_registry_r174')]
    operations=[migrations.AddField(model_name='jobopportunity',name='target_institutions',field=models.ManyToManyField(blank=True,related_name='targeted_gigs_r174',to='cwic.university'))]
