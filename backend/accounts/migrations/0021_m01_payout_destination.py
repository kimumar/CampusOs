from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('accounts','0020_m01_student_withdrawal')]
    operations=[migrations.AddField(model_name='studentwithdrawalm01',name=name,field=models.CharField(max_length=length,blank=True,editable=False,default=''),preserve_default=False) for name,length in [('destination_digest',64),('destination_bank',6),('destination_last4',4),('destination_evidence',64)]]
