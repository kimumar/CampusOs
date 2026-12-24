from django.db import migrations, models

def seed(apps,schema_editor):
    from cwic.institution_registry_rules_r174 import load_rows,reconcile
    U=apps.get_model('cwic','University');db=schema_editor.connection.alias
    rows=load_rows()
    existing=[dict(id=u.pk,code=u.code,name=u.name,registry_key=u.registry_key,aliases=u.registry_metadata.get('aliases',[])) for u in U.objects.using(db).all()]
    for pk,row in reconcile(rows,existing):
        metadata={k:v for k,v in row.items() if k not in ('key','name')}
        if pk is None:
            U.objects.using(db).create(code=row['key'],name=row['name'],registry_key=row['key'],registry_metadata=metadata)
        else:
            # Preserve pre-existing name and code as aliases and preserve PK and all references.
            u=U.objects.using(db).get(pk=pk)
            metadata['aliases']=list(dict.fromkeys([*metadata['aliases'],u.name,u.code]))
            U.objects.using(db).filter(pk=pk).update(registry_key=row['key'],registry_metadata=metadata,name=row['name'])

class Migration(migrations.Migration):
    dependencies=[('cwic','0055_career_ai_cache_r139')]
    operations=[migrations.AddField(model_name='university',name='registry_key',field=models.CharField(max_length=80,unique=True,null=True,blank=True)),migrations.AddField(model_name='university',name='registry_metadata',field=models.JSONField(default=dict,blank=True)),migrations.CreateModel(name='InstitutionCampusR174',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('code',models.SlugField(max_length=80)),('name',models.CharField(max_length=200)),('location',models.CharField(max_length=200,blank=True)),('source',models.URLField(max_length=1000)),('reviewed_on',models.DateField()),('institution',models.ForeignKey(on_delete=models.PROTECT,related_name='reviewed_campuses_r174',to='cwic.university'))],options={'constraints':[models.UniqueConstraint(fields=('institution','code'),name='cwic_r174_campus_code')]}),migrations.RunPython(seed,migrations.RunPython.noop)]
