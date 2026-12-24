from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0005_sourceevidence037')]
    operations=[migrations.AddIndex(model_name='maintenancerun',index=models.Index(fields=['task','-id'],name='gigs_task_recent055')),migrations.AddIndex(model_name='maintenancerun',index=models.Index(fields=['task','started_at'],name='gigs_task_start055')),migrations.AddIndex(model_name='maintenancerun',index=models.Index(fields=['task','finished_at'],name='gigs_task_finish055'))]
