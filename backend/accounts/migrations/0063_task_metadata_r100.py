from django.db import migrations,models

class Migration(migrations.Migration):
    dependencies=[('accounts','0062_offline_grant_r99')]
    operations=[migrations.AlterField(model_name='academicrecord',name='kind',field=models.CharField(max_length=16,choices=[('course','Course'),('lecture','Lecture'),('lesson_note','Lesson note'),('recall_session','Recall session'),('task','Academic task metadata')]))]
