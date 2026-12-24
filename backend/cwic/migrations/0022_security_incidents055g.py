from django.db import migrations,models
class Migration(migrations.Migration):
    dependencies=[('cwic','0021_android_lifecycle055f')]
    operations=[
        migrations.CreateModel(name="SecurityIncidentSignal",fields=[("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("event",models.OneToOneField(on_delete=models.CASCADE,to="cwic.domainevent"))]),
        migrations.CreateModel(name='SecurityIncident',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('account_id',models.UUIDField()),('day',models.DateField()),('first_event_id',models.PositiveBigIntegerField()),('last_event_id',models.PositiveBigIntegerField(default=0)),('last_seen',models.DateTimeField(null=True)),('score',models.PositiveSmallIntegerField(default=0)),('signal_count',models.PositiveBigIntegerField(default=0)),('status',models.CharField(default='open',max_length=12))],options={'constraints':[models.UniqueConstraint(fields=('account_id','day'),name='cwic_security_incident_day')],'indexes':[models.Index(fields=['-last_seen'],name='cwic_incident_recent')]}),
        migrations.CreateModel(name='TrialKeyContinuity',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('name',models.CharField(max_length=32,unique=True)),('fingerprints',models.JSONField(default=list))]),
        migrations.CreateModel(name='SecurityIncidentCursor',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('name',models.CharField(max_length=32,unique=True)),('last_event_id',models.PositiveBigIntegerField(default=0))]),
    ]
