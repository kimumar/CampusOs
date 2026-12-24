from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('campus_gigs','0007_report055j'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='JobApplication055k',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('status',models.CharField(max_length=20,choices=[('preparing','Preparing'),('applied','Applied'),('interview','Interview'),('offer','Offer'),('closed','Closed')])),('updated_at',models.DateTimeField(auto_now=True)),('user',models.ForeignKey(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),('job',models.ForeignKey(on_delete=deletion.PROTECT,related_name='tracked_applications055k',to='campus_gigs.jobopportunity'))],options={'constraints':[models.UniqueConstraint(fields=('user','job'),name='gigs055k_application_unique')]})]
