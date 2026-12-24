from django.conf import settings
from django.db import migrations, models
from django.db.models import Q

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name='Department', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('code', models.SlugField(max_length=80, unique=True)),
            ('name', models.CharField(max_length=160)),
        ], options={}),
        migrations.CreateModel(name='University', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('code', models.SlugField(max_length=80, unique=True)),
            ('name', models.CharField(max_length=200)),
        ], options={}),
        migrations.CreateModel(name='AcademicUnit', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('university', models.ForeignKey('cwic.university', on_delete=models.PROTECT)),
            ('department', models.ForeignKey('cwic.department', on_delete=models.PROTECT)),
            ('faculty', models.CharField(max_length=120)),
        ], options={'constraints': [models.UniqueConstraint(fields=['university', 'department'], name='cwic_unit_unique')]}),
        migrations.CreateModel(name='AcademicMembership', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('user', models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)),
            ('unit', models.ForeignKey('cwic.academicunit', on_delete=models.PROTECT)),
            ('level', models.CharField(max_length=40)),
            ('verified', models.BooleanField(default=False)),
            ('updated_at', models.DateTimeField(auto_now=True)),
        ], options={}),
        migrations.CreateModel(name='DepartmentCompatibility', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('first', models.ForeignKey('cwic.department', on_delete=models.CASCADE, related_name='+')),
            ('second', models.ForeignKey('cwic.department', on_delete=models.CASCADE, related_name='+')),
            ('approved', models.BooleanField(default=False)),
        ], options={'constraints': [models.UniqueConstraint(fields=['first', 'second'], name='cwic_compatible_unique'), models.CheckConstraint(condition=Q(first__lt=models.F('second')), name='cwic_compatible_order')]}),
        migrations.CreateModel(name='RepresentativeGrant', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('user', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)),
            ('unit', models.ForeignKey('cwic.academicunit', on_delete=models.PROTECT)),
            ('level', models.CharField(max_length=40)),
            ('expires_at', models.DateTimeField()),
            ('active', models.BooleanField(default=True)),
        ], options={'constraints': [models.UniqueConstraint(fields=['user', 'unit', 'level'], name='cwic_grant_unique')]}),
        migrations.CreateModel(name='Announcement', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('university', models.ForeignKey('cwic.university', on_delete=models.PROTECT)),
            ('unit', models.ForeignKey('cwic.academicunit', null=True, blank=True, on_delete=models.PROTECT)),
            ('level', models.CharField(max_length=40, blank=True)),
            ('publisher', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ('title', models.CharField(max_length=160)),
            ('body', models.TextField(max_length=4000)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('expires_at', models.DateTimeField()),
            ('withdrawn', models.BooleanField(default=False)),
        ], options={'indexes': [models.Index(fields=['university', 'withdrawn', '-id'], name='cwic_notice_feed')]}),
        migrations.CreateModel(name='Circle', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('department', models.ForeignKey('cwic.department', on_delete=models.PROTECT)),
            ('university', models.ForeignKey('cwic.university', null=True, blank=True, on_delete=models.PROTECT)),
            ('creator', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ('title', models.CharField(max_length=120)),
            ('active', models.BooleanField(default=True)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={}),
        migrations.CreateModel(name='CircleMembership', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('circle', models.ForeignKey('cwic.circle', on_delete=models.CASCADE)),
            ('user', models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={'constraints': [models.UniqueConstraint(fields=['circle', 'user'], name='cwic_circle_member_unique')]}),
        migrations.CreateModel(name='Opportunity', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('title', models.CharField(max_length=200)),
            ('source_url', models.URLField(max_length=1000, unique=True)),
            ('evidence', models.TextField(max_length=4000)),
            ('deadline', models.DateTimeField(null=True, blank=True)),
            ('verified_at', models.DateTimeField(null=True, blank=True)),
            ('published', models.BooleanField(default=False)),
            ('category', models.CharField(max_length=40)),
        ], options={}),
        migrations.CreateModel(name='WorkLifeTool', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('tool_id', models.SlugField(max_length=80, unique=True)),
            ('name', models.CharField(max_length=120)),
            ('url', models.URLField(max_length=2048)),
            ('category', models.CharField(max_length=80)),
            ('active', models.BooleanField(default=True)),
        ], options={}),
        migrations.CreateModel(name='JournalEntry', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('reference', models.CharField(max_length=160, unique=True)),
            ('occurred_at', models.DateTimeField()),
            ('description', models.CharField(max_length=240)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={}),
        migrations.CreateModel(name='JournalLine', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('entry', models.ForeignKey('cwic.journalentry', on_delete=models.PROTECT, related_name='lines')),
            ('account', models.CharField(max_length=80)),
            ('debit_kobo', models.PositiveBigIntegerField(default=0)),
            ('credit_kobo', models.PositiveBigIntegerField(default=0)),
        ], options={'constraints': [models.CheckConstraint(condition=Q(debit_kobo__gt=0, credit_kobo=0) | Q(credit_kobo__gt=0, debit_kobo=0), name='cwic_journal_one_side')]}),
        migrations.CreateModel(name='DomainEvent', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('key', models.CharField(max_length=160, unique=True)),
            ('kind', models.CharField(max_length=100)),
            ('version', models.PositiveSmallIntegerField(default=1)),
            ('payload', models.JSONField(default=dict)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
        ], options={'indexes': [models.Index(fields=['kind', 'id'], name='cwic_event_kind_id')]}),
    ]
