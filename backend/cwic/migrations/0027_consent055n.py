from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0026_finance055m'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[migrations.CreateModel(name='OptionalConsent055n',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('user',models.ForeignKey(on_delete=deletion.CASCADE,to=settings.AUTH_USER_MODEL)),('document',models.ForeignKey(on_delete=deletion.PROTECT,to='cwic.policydocument')),('granted',models.BooleanField()),('recorded_at',models.DateTimeField(auto_now_add=True))],options={'indexes':[models.Index(fields=['user','document','-id'],name='cwic_consent055n_latest')]})]
