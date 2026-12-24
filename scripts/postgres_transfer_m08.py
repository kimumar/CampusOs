"""Disposable local PostgreSQL transfer rehearsal, NOT a production cutover.
Run with reviewed dependencies and a private, migrated, frozen SQLite snapshot.
The destination must be a separately created and migrated cw_rehearsal_* DB on
loopback. Never connect this tool to a deployed database. No provider calls.
"""
import argparse,hashlib,json,os,re,tempfile
from pathlib import Path
from urllib.parse import urlsplit,unquote
from m01_install_transaction import sha,check_db
from rehearse_m01_migration import sqlite_copy,configure

def validate_destination(url):
    parsed=urlsplit(url)
    if parsed.scheme not in ('postgres','postgresql') or parsed.hostname not in ('127.0.0.1','::1') or not re.fullmatch(r'/cw_rehearsal_[a-z0-9_]{8,40}',unquote(parsed.path)) or parsed.query or parsed.fragment or not parsed.username or not parsed.password:
        raise ValueError('Explicit disposable loopback PostgreSQL database required')
    return unquote(parsed.path[1:])

def table_digest(rows,encoder):
    # A multiset independent of database ordering/collation. No values are reported.
    hashes=[]
    for row in rows:
        hashes.append(hashlib.sha256(json.dumps(row,cls=encoder,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).digest())
    return {'count':len(hashes),'sha256':hashlib.sha256(b''.join(sorted(hashes))).hexdigest()}

def transfer(source,target):
    from django.apps import apps
    from django.core.serializers.json import DjangoJSONEncoder
    from datetime import datetime,time,date
    class ExactEncoder(DjangoJSONEncoder):
        def default(self,value):
            # DjangoJSONEncoder rounds datetimes to milliseconds; preserve microseconds.
            if isinstance(value,(datetime,time,date)):return value.isoformat()
            if isinstance(value,(bytes,memoryview)):return {'__binary_hex__':bytes(value).hex()}
            return super().default(value)
    from django.db import transaction
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.recorder import MigrationRecorder
    if source.vendor!='sqlite' or target.vendor!='postgresql':raise ValueError('Expected SQLite and disposable PostgreSQL')
    models=[m for m in apps.get_models(include_auto_created=True) if m._meta.managed and not m._meta.proxy and not m._meta.swapped]
    tables={m._meta.db_table:m for m in models}
    if len(tables)!=len(models):raise ValueError('Ambiguous model table inventory')
    expected=set(tables)|{'django_migrations'}
    for connection in (source,target):
        if set(connection.introspection.table_names())!=expected:raise ValueError('Unmapped or missing tables; explicit review required')
        executor=MigrationExecutor(connection);executor.loader.check_consistent_history(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):raise ValueError('Both databases must already have the complete candidate schema')
    if set(MigrationRecorder(source).applied_migrations())!=set(MigrationRecorder(target).applied_migrations()):raise ValueError('Migration history differs')
    source_alias=source.alias;target_alias=target.alias
    # Only standard migrated lookup seeds may be present before the transaction.
    seeds={'django_content_type','auth_permission'}
    with transaction.atomic(using=target_alias), target.cursor() as cursor:
        quote=target.ops.quote_name
        cursor.execute('SELECT current_database()')
        if cursor.fetchone()[0]!=target.settings_dict['NAME']:raise ValueError('Destination identity changed')
        cursor.execute('LOCK TABLE '+','.join(quote(t) for t in sorted(tables))+' IN ACCESS EXCLUSIVE MODE NOWAIT')
        for table,model in tables.items():
            if table not in seeds and model._base_manager.using(target_alias).exists():raise ValueError('Destination contains application data; refusing overwrite')
            for connection in (source,target):
                with connection.cursor() as cur:
                    columns={f.name for f in connection.introspection.get_table_description(cur,table)}
                    if columns!={f.column for f in model._meta.local_concrete_fields}:raise ValueError('Unmapped columns: '+table)
        cursor.execute('SET CONSTRAINTS ALL DEFERRED')
        cursor.execute('TRUNCATE TABLE '+','.join(quote(t) for t in sorted(tables)))
        expected_digests={}
        for table,model in sorted(tables.items()):
            fields=list(model._meta.local_concrete_fields);names=[f.attname for f in fields]
            source_rows=model._base_manager.using(source_alias).values_list(*names)
            expected_digests[table]=table_digest(source_rows.iterator(chunk_size=500),ExactEncoder)
            sql='INSERT INTO '+quote(table)+' ('+','.join(quote(f.column) for f in fields)+') VALUES ('+','.join(['%s']*len(fields))+')'
            batch=[]
            for row in source_rows.iterator(chunk_size=500):
                batch.append(tuple(f.get_db_prep_save(v,connection=target) for f,v in zip(fields,row)))
                if len(batch)==500:cursor.executemany(sql,batch);batch=[]
            if batch:cursor.executemany(sql,batch)
            if table_digest(model._base_manager.using(target_alias).values_list(*names).iterator(chunk_size=500),ExactEncoder)!=expected_digests[table]:raise ValueError('Row mismatch: '+table)
        cursor.execute('SET CONSTRAINTS ALL IMMEDIATE')
        # setval is nontransactional; ALTER SEQUENCE RESTART is transactional.
        # Resolve the sequence through PostgreSQL's own catalog, never interpolate
        # untrusted configuration or a caller-provided sequence name.
        for table,model in sorted(tables.items()):
            for field in model._meta.local_concrete_fields:
                if field.get_internal_type() not in ('AutoField','BigAutoField','SmallAutoField'):continue
                cursor.execute('SELECT pg_get_serial_sequence(%s,%s)',[quote(table),field.column])
                seq=cursor.fetchone()[0]
                if not seq:raise ValueError('Missing owned auto-field sequence')
                cursor.execute('SELECT n.nspname,c.relname,s.seqmin,s.seqmax,s.seqincrement FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_sequence s ON s.seqrelid=c.oid WHERE c.oid=%s::regclass',[seq])
                schema,name,minimum,maximum,increment=cursor.fetchone()
                if increment!=1:raise ValueError('Unsupported auto-field sequence increment')
                cursor.execute('SELECT max('+quote(field.column)+') FROM '+quote(table))
                largest=cursor.fetchone()[0]
                restart=minimum if largest is None else max(minimum,largest+1)
                if not minimum<=restart<=maximum:raise ValueError('Auto-field sequence exhausted')
                cursor.execute('ALTER SEQUENCE '+quote(schema)+'.'+quote(name)+' RESTART WITH '+str(int(restart)))
    return {'tables':len(tables),'rows':sum(x['count'] for x in expected_digests.values()),'row_digests':expected_digests,'scope':'disposable PostgreSQL rehearsal only','production_authorized':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot',required=True,type=Path);p.add_argument('--sha256',required=True);p.add_argument('--confirm-disposable',action='store_true');a=p.parse_args()
    url=os.environ.get('CW_REHEARSAL_POSTGRES_URL','')
    name=validate_destination(url)
    if not a.confirm_disposable:raise ValueError('Explicit disposable destination confirmation required')
    check_db(a.snapshot)
    if sha(a.snapshot)!=a.sha256:raise ValueError('Source snapshot fingerprint mismatch')
    with tempfile.TemporaryDirectory(prefix='cw-pg-rehearsal-') as directory:
        work=Path(directory);copy=work/'source.sqlite3';sqlite_copy(a.snapshot,copy)
        if sha(a.snapshot)!=a.sha256:raise ValueError('Source changed during snapshot')
        configure(copy,work)
        import django,dj_database_url
        from django.conf import settings
        settings.DATABASES['cw_rehearsal']=dj_database_url.parse(url,conn_max_age=0)
        if settings.DATABASES['cw_rehearsal']['NAME']!=name:raise ValueError('Destination parse mismatch')
        django.setup()
        from django.db import connections
        try:result=transfer(connections['default'],connections['cw_rehearsal'])
        finally:connections.close_all()
        print(json.dumps(result,sort_keys=True))
if __name__=='__main__':
    try:main()
    except Exception as exc:
        # Exceptions from DB libraries can contain credentials or row values.
        print('Transfer rehearsal failed; transaction rolled back where active. Error class:',type(exc).__name__,file=__import__('sys').stderr);raise SystemExit(2)
