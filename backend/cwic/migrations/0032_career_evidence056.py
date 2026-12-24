from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('cwic','0031_public_source_cache056')]
    operations=[
        migrations.AlterField(model_name='opportunitysource',name='feed_format',field=models.CharField(max_length=8,choices=[('feed','RSS/Atom'),('json','Canonical JSON'),('hub','Approved HTML hub')],default='feed')),
        migrations.AddField(model_name='opportunitysource',name='lead_origin',field=models.URLField(max_length=1000,blank=True)),
        migrations.AddField(model_name='opportunityevidence',name='funding_status',field=models.CharField(max_length=20,default='unknown')),
        migrations.AddField(model_name='opportunityevidence',name='funding_excerpt',field=models.CharField(max_length=400,blank=True)),
    ]
