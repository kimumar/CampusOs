"""Fail closed before importing Django settings or connecting to a database."""
SQLITE = 'sqlite:///:memory:'
POSTGRES = 'postgresql://cw_ci:synthetic_ci_only@127.0.0.1:5432/cw_ci'


def validate_environment(env):
    if env.get('CW_CI_SYNTHETIC') != '1' or env.get('DJANGO_DEBUG') != '1':
        raise RuntimeError('Explicit synthetic CI authorization and debug configuration required')
    if env.get('DJANGO_SETTINGS_MODULE') != 'config.settings':
        raise RuntimeError('Only the reviewed CI settings module is allowed')
    url = env.get('DATABASE_URL', SQLITE)
    if url not in (SQLITE, POSTGRES):
        raise RuntimeError('Refuse non-CI database URL')
    return url


def validate_database(config, url):
    if url == SQLITE:
        if config.get('ENGINE') != 'django.db.backends.sqlite3' or str(config.get('NAME')) != ':memory:':
            raise RuntimeError('Refuse non-memory SQLite')
    elif url == POSTGRES:
        expected = {'ENGINE':'django.db.backends.postgresql','HOST':'127.0.0.1','PORT':'5432','NAME':'cw_ci','USER':'cw_ci','PASSWORD':'synthetic_ci_only'}
        if any(str(config.get(k,'')) != v for k,v in expected.items()) or config.get('OPTIONS'):
            raise RuntimeError('Refuse non-CI PostgreSQL configuration')
    else:
        raise RuntimeError('Unsupported database URL')


# Only explicit synthetic flags and necessary process settings survive into Django.
# This is a configuration fence, not an operating-system sandbox.
def synthetic_environment(env):
    url = validate_environment(env)
    process_keys = {'PATH', 'SYSTEMROOT', 'WINDIR', 'LANG', 'LC_ALL', 'TZ', 'TEMP', 'TMP', 'TMPDIR'}
    clean = {key: value for key, value in env.items() if key in process_keys}
    clean.update({
        'CW_CI_SYNTHETIC': '1', 'DJANGO_DEBUG': '1',
        'DJANGO_SETTINGS_MODULE': 'config.settings', 'DATABASE_URL': url,
        'DJANGO_SECRET_KEY': 'synthetic-test-only-056m-not-production',
        'EMAIL_BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
        'CAMPUSOS_TEST_EMAIL_FALLBACK': '1',
        'CWIC_CANDIDATE_ENABLED': '1', 'CW_TRUST_ENABLED': '1',
        'CW_TRUST_REQUIRED': '0',
    })
    return clean
