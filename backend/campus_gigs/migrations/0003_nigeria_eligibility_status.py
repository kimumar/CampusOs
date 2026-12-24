from django.db import migrations, models

def preserve_confirmed(apps, schema_editor):
    Job = apps.get_model('campus_gigs', 'JobOpportunity')
    Job.objects.filter(nigeria_eligible=True).update(nigeria_eligibility_status='confirmed')

class Migration(migrations.Migration):
    dependencies = [('campus_gigs', '0002_jobcandidate')]
    operations = [
        migrations.AddField(model_name='jobopportunity',name='nigeria_eligibility_status',field=models.CharField(
          choices=[('confirmed','Nigeria confirmed'),('potential','Nigeria not excluded; confirm with employer'),('excluded','Nigeria excluded'),('unknown','Eligibility not reviewed')],
          db_index=True,default='unknown',max_length=16)),
        migrations.RunPython(preserve_confirmed, migrations.RunPython.noop),
    ]
