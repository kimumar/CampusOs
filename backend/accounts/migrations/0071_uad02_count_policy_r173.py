from django.db import migrations, models


def effective_policy(apps, schema_editor):
    # Immutable deployment boundary; never backdate, recompute or modify vested claims.
    Event = apps.get_model('cwic', 'DomainEvent')
    Event.objects.using(schema_editor.connection.alias).get_or_create(
        key='uad02-r173-policy-v3', defaults={'kind':'business.uad02_policy_r173',
        'payload':{'version':'R173-count-v3','initial_kobo':200000,'renewal_bps':2500,
                   'renewal_limit':4,'previous':'R166-window','basis':'original_campaign_submission'}})
    Event.objects.using(schema_editor.connection.alias).get_or_create(key='commercial-availability-r173-boundary', defaults={'kind':'business.commercial_launch_boundary_r173','payload':{'paid_delivery_default':False,'student_deals':False,'advertisement_directory':False,'internal_plus':True}})


class Migration(migrations.Migration):
    dependencies=[('accounts','0070_self_selected_university_m27a')]
    operations=[
        migrations.RemoveConstraint(model_name='businesscampaigncommissionclaimm26a',name='m26a_claim_policy_window'),
        migrations.AddConstraint(model_name='businesscampaigncommissionclaimm26a',constraint=models.CheckConstraint(
            name='m26a_claim_policy_window', condition=(
                models.Q(product_type='listing',listing_policy__isnull=False,window_start__isnull=True,window_end__isnull=True)|
                models.Q(product_type='university_ad',listing_policy__isnull=True,window_start__isnull=False,window_end__gt=models.F('window_start'))|
                models.Q(product_type='university_ad',listing_policy__isnull=True,window_start__isnull=True,window_end__isnull=True)))),
        migrations.RunPython(effective_policy, reverse_code=migrations.RunPython.noop),
    ]
