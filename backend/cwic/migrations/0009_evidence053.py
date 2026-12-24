from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[('cwic','0008_sources053')]
    operations=[migrations.CreateModel(name='FinanceAttachment',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('sha256',models.CharField(max_length=64,unique=True)),('content',models.BinaryField(editable=False)),('content_type',models.CharField(max_length=32)),('size',models.PositiveIntegerField()),('uploaded_by',models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),('created_at',models.DateTimeField(auto_now_add=True))],options={'constraints':[models.CheckConstraint(condition=models.Q(('size__gt',0),('size__lte',1048576)),name='cwic_finance_attachment_bound')]})]
