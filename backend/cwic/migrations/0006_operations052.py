from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0005_circles_opps052')]
    operations=[migrations.CreateModel(name='OperationRun',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('task',models.CharField(max_length=60,unique=True)),('last_success',models.DateTimeField(null=True,blank=True)),('next_due',models.DateTimeField(db_index=True)),('lease_until',models.DateTimeField(null=True,blank=True)),('lease_id',models.CharField(max_length=64,blank=True)),('failures',models.PositiveSmallIntegerField(default=0)),('last_error',models.CharField(max_length=100,blank=True)),('summary',models.JSONField(default=dict))])]
