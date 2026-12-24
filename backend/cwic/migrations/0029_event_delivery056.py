from django.db import migrations,models
import django.db.models.deletion
import django.utils.timezone

class Migration(migrations.Migration):
    dependencies=[('cwic','0028_community055n')]
    operations=[migrations.CreateModel(name='EventDelivery056',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('consumer',models.SlugField(max_length=80)),('status',models.CharField(default='pending',max_length=12)),
        ('attempts',models.PositiveSmallIntegerField(default=0)),('next_due',models.DateTimeField(default=django.utils.timezone.now)),
        ('lease_id',models.CharField(blank=True,max_length=32)),('lease_until',models.DateTimeField(blank=True,null=True)),
        ('last_error',models.CharField(blank=True,max_length=100)),('completed_at',models.DateTimeField(blank=True,null=True)),
        ('event',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name='deliveries056',to='cwic.domainevent'))],
        options={'constraints':[models.UniqueConstraint(fields=('event','consumer'),name='cwic_event056_once'),models.CheckConstraint(condition=models.Q(status__in=['pending','running','done','dead']),name='cwic_event056_status')],
                 'indexes':[models.Index(fields=['consumer','status','next_due'],name='cwic_event056_due')]})]
