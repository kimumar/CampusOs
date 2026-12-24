from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('cwic','0032_career_evidence056')]
    operations=[
        migrations.AddField(model_name='opportunitysource',name='auto_managed',field=models.BooleanField(default=False)),
        migrations.AddField(model_name='opportunitysource',name='owner_blocked',field=models.BooleanField(default=False)),
        migrations.AddField(model_name='opportunitysource',name='permission_digest',field=models.CharField(max_length=64,blank=True)),
        migrations.AddField(model_name='opportunitysource',name='permission_expires',field=models.DateTimeField(null=True,blank=True)),
        migrations.AddField(model_name='opportunitysource',name='qualification_due',field=models.DateTimeField(null=True,blank=True,db_index=True)),
        migrations.AddField(model_name='opportunitysource',name='qualification_score',field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='opportunitysource',name='qualification_reason',field=models.CharField(max_length=160,blank=True)),
    ]
