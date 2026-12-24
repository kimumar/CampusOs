from django.db import migrations, models
class Migration(migrations.Migration):
    dependencies = [("campus_gigs", "0001_initial")]
    operations = [migrations.CreateModel(name="JobCandidate",fields=[
        ("id",models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("source_name",models.CharField(max_length=120)),
        ("source_id",models.CharField(max_length=160)),
        ("employer",models.CharField(max_length=200)),
        ("title",models.CharField(max_length=240)),
        ("location",models.CharField(max_length=160,blank=True)),
        ("description",models.TextField(blank=True)),
        ("application_url",models.URLField(max_length=1200)),
        ("discovered_at",models.DateTimeField(auto_now=True)),
        ("review_status",models.CharField(max_length=24,default="pending")),
    ]),migrations.AddConstraint(model_name="jobcandidate",constraint=models.UniqueConstraint(fields=("source_name","source_id"),name="gigs_unique_candidate"))]
