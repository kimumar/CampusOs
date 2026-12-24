from django.db import migrations,models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0029_event_delivery056')]
    operations=[migrations.CreateModel(name='MentorshipMilestone056',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('title',models.CharField(max_length=160)),('completed',models.BooleanField(default=False)),
        ('created_at',models.DateTimeField(auto_now_add=True)),('updated_at',models.DateTimeField(auto_now=True)),
        ('mentorship',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='milestones056',to='cwic.mentorship055n'))],
        options={'constraints':[models.UniqueConstraint(fields=('mentorship','title'),name='cwic_mentor056_milestone_once')]})]
