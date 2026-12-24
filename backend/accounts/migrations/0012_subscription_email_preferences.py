from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts', '0011_partner_link_tracking_commission'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='SubscriptionEmailPreference', fields=[
        ('id',models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('opted_in',models.BooleanField(default=False)),
        ('last_sent_at',models.DateTimeField(blank=True,null=True)),
        ('created_at',models.DateTimeField(auto_now_add=True)),
        ('updated_at',models.DateTimeField(auto_now=True)),
        ('user',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='subscription_email_preferences',to=settings.AUTH_USER_MODEL)),
    ])]
