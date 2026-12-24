ARG CW_PYTHON_IMAGE
FROM ${CW_PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app/backend
RUN groupadd --gid 10001 campus && useradd --uid 10001 --gid 10001 --no-create-home campus && mkdir -p /srv/static /srv/media /srv/state && chown -R campus:campus /srv
COPY backend/requirements.txt backend/requirements-linux-x86_64.lock /tmp/
COPY scripts/dependency_lock_m08.py /tmp/dependency_lock_m08.py
RUN python /tmp/dependency_lock_m08.py /tmp/requirements.txt /tmp/requirements-linux-x86_64.lock --check-versions && pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/requirements-linux-x86_64.lock && pip check
COPY --chown=campus:campus backend/ /app/backend/
USER campus
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "60", "--access-logfile", "-"]
