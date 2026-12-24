from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies=[('cwic','0051_android_restore_r109')]
    operations=[
        migrations.AddIndex(model_name='journalentry',index=models.Index(fields=['occurred_at','id'],name='cw_journal_time_r114')),
        migrations.AddIndex(model_name='journalline',index=models.Index(fields=['account','entry'],name='cw_jline_acct_entry_r114')),
    ]
