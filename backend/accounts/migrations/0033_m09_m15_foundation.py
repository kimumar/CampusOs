from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion as d

class Migration(migrations.Migration):
    dependencies=[('accounts','0032_m05_sponsorship')]
    operations=[
        migrations.CreateModel(name='BusinessPolicyM09',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('configuration',models.JSONField()),('effective_at',models.DateTimeField(db_index=True)),('created_at',models.DateTimeField(auto_now_add=True)),
            ('actor',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('reason',models.CharField(max_length=240)),('previous',models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='+',to='accounts.businesspolicym09'))]),
        migrations.CreateModel(name='AmbassadorAppointmentM12',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),
            ('user',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('university',models.ForeignKey(on_delete=d.PROTECT,to='cwic.university')),
            ('role',models.CharField(max_length=16)),('cohort',models.CharField(default='lagos-founding',max_length=32)),('state',models.CharField(default='invited',max_length=12)),
            ('agreement_text',models.TextField()),('agreement_digest',models.CharField(max_length=64)),('appointed_by',models.ForeignKey(on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),
            ('created_at',models.DateTimeField(auto_now_add=True)),('accepted_at',models.DateTimeField(blank=True,null=True)),('ended_at',models.DateTimeField(blank=True,null=True))],options={'constraints':[
            models.CheckConstraint(condition=models.Q(role__in=['lead','growth','media','partnerships','community']),name='m12_known_role'),models.CheckConstraint(condition=models.Q(state__in=['invited','accepted','ended']),name='m12_known_state'),models.UniqueConstraint(fields=['user'],condition=models.Q(state__in=['invited','accepted']),name='m12_one_open_user'),models.UniqueConstraint(fields=['university','cohort','role'],condition=models.Q(state__in=['invited','accepted']),name='m12_one_open_slot')]}),
        migrations.CreateModel(name='CommercialLeadM15',fields=[
            ('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('appointment',models.ForeignKey(on_delete=d.PROTECT,to='accounts.ambassadorappointmentm12')),('title',models.CharField(max_length=160)),('category',models.CharField(max_length=32)),('description',models.TextField(max_length=2000)),('proposed_net_kobo',models.PositiveBigIntegerField()),('policy',models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,to='accounts.businesspolicym09')),('rate_bps',models.PositiveIntegerField()),('state',models.CharField(default='submitted',max_length=12)),('created_at',models.DateTimeField(auto_now_add=True)),('reviewed_at',models.DateTimeField(blank=True,null=True)),('reviewed_by',models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,related_name='+',to=settings.AUTH_USER_MODEL)),('review_note',models.CharField(blank=True,max_length=240))],options={'constraints':[models.CheckConstraint(condition=models.Q(rate_bps__lte=10000),name='m15_rate_bounded'),models.CheckConstraint(condition=models.Q(state__in=['submitted','reviewed','rejected']),name='m15_lead_state')]})]
