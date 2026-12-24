from django.db import migrations,models
import django.db.models.deletion as deletion

class Migration(migrations.Migration):
    dependencies=[('cwic','0012_governance054')]
    operations=[migrations.CreateModel(name='CircleObjective',fields=[
        ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
        ('title',models.CharField(max_length=160)),('completed',models.BooleanField(default=False)),
        ('created_at',models.DateTimeField(auto_now_add=True)),
        ('circle',models.ForeignKey(on_delete=deletion.CASCADE,to='cwic.circle'))],
        options={'constraints':[models.UniqueConstraint(fields=('circle','title'),name='cwic_circle_objective_once')]})]
