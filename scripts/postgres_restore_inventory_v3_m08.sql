\set ON_ERROR_STOP on
-- Quiesced source or disposable restored database, deterministic row multiset.
-- Full per-table sorted digest; PostgreSQL aggregate memory limit fails closed.
SET TIME ZONE 'UTC';
SET DateStyle = 'ISO, YMD';
SET bytea_output = 'hex';
SET extra_float_digits = 3;
SELECT format($q$SELECT jsonb_build_object('kind','table','schema',%L,'name',%L,'rows',count(*),'row_sha256',encode(sha256(convert_to(coalesce(string_agg(h,'' ORDER BY h COLLATE "C"),''),'UTF8')),'hex')) FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex') AS h FROM %I.%I AS t) AS hashes;$q$,n.nspname,c.relname,n.nspname,c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind IN ('r','p')
ORDER BY n.nspname COLLATE "C",c.relname COLLATE "C"
\gexec
SELECT format('SELECT jsonb_build_object(''kind'',''sequence'',''schema'',%L,''name'',%L,''last_value'',last_value,''is_called'',is_called) FROM %I.%I;', n.nspname,c.relname,n.nspname,c.relname)
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='public' AND c.relkind='S'
ORDER BY n.nspname COLLATE "C",c.relname COLLATE "C"
\gexec
