from django.db import migrations,models
import django.db.models.deletion as deletion
import django.utils.timezone

class Migration(migrations.Migration):
    dependencies=[('cwic','0015_system055c')]
    operations=[
        migrations.CreateModel(name='InstitutionalNoticeSource',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('name',models.CharField(max_length=160)),('feed_url',models.URLField(max_length=1000,unique=True)),('allowed_hosts',models.JSONField(default=list)),('permission_note',models.CharField(max_length=500)),('approved',models.BooleanField(default=False)),('next_due',models.DateTimeField(db_index=True,default=django.utils.timezone.now)),('refresh_hours',models.PositiveSmallIntegerField(default=24)),('last_success',models.DateTimeField(blank=True,null=True)),('failures',models.PositiveSmallIntegerField(default=0)),('last_error',models.CharField(blank=True,max_length=100)),('university',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.university'))]),
        migrations.CreateModel(name='InstitutionalNoticeCandidate',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('source_url',models.URLField(max_length=1000)),('title',models.CharField(max_length=160)),('body',models.TextField(max_length=3900)),('content_sha256',models.CharField(max_length=64)),('fetched_at',models.DateTimeField()),('status',models.CharField(default='review',max_length=20)),('announcement',models.ForeignKey(blank=True,null=True,on_delete=deletion.PROTECT,to='cwic.announcement')),('source',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.institutionalnoticesource'))],options={'constraints':[models.UniqueConstraint(fields=('source','source_url'),name='cwic_institution_notice_once')],'indexes':[models.Index(fields=['status','fetched_at'],name='cwic_institution_review')]}),
    ]
