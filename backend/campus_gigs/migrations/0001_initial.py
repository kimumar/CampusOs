from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="JobSource", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120, unique=True)),
            ("base_url", models.URLField(max_length=800)),
            ("access_method", models.CharField(default="official", max_length=40)),
            ("terms_checked_at", models.DateTimeField(blank=True, null=True)),
            ("distribution_permitted", models.BooleanField(default=False)),
            ("enabled", models.BooleanField(default=False)),
            ("last_success", models.DateTimeField(blank=True, null=True)),
            ("last_error", models.TextField(blank=True))]),
        migrations.CreateModel(name="CareerCategory", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("slug", models.SlugField(unique=True)),
            ("name", models.CharField(max_length=120)),
            ("academic_families", models.JSONField(blank=True, default=list))]),
        migrations.CreateModel(name="MaintenanceRun", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("task", models.CharField(max_length=80)),
            ("started_at", models.DateTimeField(default=django.utils.timezone.now)),
            ("finished_at", models.DateTimeField(blank=True, null=True)),
            ("status", models.CharField(default="running", max_length=24)),
            ("details", models.JSONField(blank=True, default=dict))]),
        migrations.CreateModel(name="StudentJobPreference", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("residence_state", models.CharField(blank=True, max_length=64)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="job_preference", to=settings.AUTH_USER_MODEL))]),
        migrations.CreateModel(name="JobOpportunity", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("external_job_id", models.CharField(max_length=160)),
            ("title", models.CharField(max_length=240)),
            ("employer", models.CharField(max_length=200)),
            ("description", models.TextField(blank=True)),
            ("arrangement", models.CharField(choices=[("remote", "Remote"), ("onsite", "On-site"), ("hybrid", "Hybrid")], max_length=12)),
            ("state", models.CharField(blank=True, max_length=64)),
            ("city", models.CharField(blank=True, max_length=120)),
            ("nigeria_eligible", models.BooleanField(default=False)),
            ("paid_confirmed", models.BooleanField(default=False)),
            ("undergraduate_eligible", models.BooleanField(default=False)),
            ("compensation", models.CharField(blank=True, max_length=160)),
            ("application_url", models.URLField(max_length=1200)),
            ("source_evidence", models.TextField(blank=True)),
            ("reported_closed", models.BooleanField(default=False)),
            ("published_at", models.DateTimeField(blank=True, null=True)),
            ("deadline", models.DateTimeField(blank=True, null=True)),
            ("last_verified", models.DateTimeField(blank=True, null=True)),
            ("active", models.BooleanField(default=False)),
            ("source", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="jobs", to="campus_gigs.jobsource")),
            ("categories", models.ManyToManyField(blank=True, to="campus_gigs.careercategory")),
        ], options={"indexes": [models.Index(fields=["active", "arrangement", "state"], name="gigs_filter_idx")]}),
        migrations.CreateModel(name="DepartmentCareerMatch", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("department_name", models.CharField(max_length=160)),
            ("category", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="campus_gigs.careercategory"))]),
        migrations.AddConstraint(model_name="jobopportunity", constraint=models.UniqueConstraint(fields=("source", "external_job_id"), name="gigs_unique_source_job")),
        migrations.AddConstraint(model_name="departmentcareermatch", constraint=models.UniqueConstraint(fields=("department_name", "category"), name="gigs_department_category")),
    ]
