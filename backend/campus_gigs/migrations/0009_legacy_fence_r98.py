from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0008_application055k')]
    operations=[migrations.CreateModel(name='LegacyWorkerFenceR98',fields=[('scope',models.CharField(max_length=32,primary_key=True,serialize=False)),('generation',models.PositiveBigIntegerField(default=0))]),
        migrations.AddIndex(model_name='jobopportunity',index=models.Index(fields=['active','deadline','id'],name='gigs_expiry_r98_idx')),
        migrations.AddIndex(model_name='jobopportunity',index=models.Index(fields=['active','last_verified','id'],name='gigs_verified_r98_idx'))]
