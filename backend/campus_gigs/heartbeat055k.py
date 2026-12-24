"""Independent worker liveness updates; writer lock remains authoritative."""
from contextlib import contextmanager
from threading import Event,Thread
from django.db import close_old_connections,connections,transaction
from django.utils import timezone
from .models import MaintenanceRun
TASK='gigs055k_heartbeat'

@contextmanager
def heartbeat(worker):
    from .legacy_fence_r98 import ACTIVE,assert_generation
    active=ACTIVE.get()
    if active is None:raise RuntimeError('Heartbeat requires an admitted recruitment worker')
    generation,_,_,epoch=active
    from cwic.worker_write_fence_r110 import check_host_epoch
    row=MaintenanceRun.objects.create(task=TASK,details={'worker_id':worker.pk,'heartbeat_at':timezone.now().isoformat()})
    stop=Event()
    def run():
        try:
            while not stop.wait(60):
                try:
                    close_old_connections()
                    with transaction.atomic():
                        check_host_epoch(epoch,write=True)
                        assert_generation('gigs',generation,write=True)
                        MaintenanceRun.objects.filter(pk=row.pk,status='running').update(details={'worker_id':worker.pk,'heartbeat_at':timezone.now().isoformat()})
                except Exception:
                    # Lock contention or DB outage is not proof the process died.
                    pass
                finally:connections.close_all()
        finally:connections.close_all()
    thread=Thread(target=run,daemon=True,name='campus-gigs-heartbeat');thread.start()
    try:yield
    finally:
        stop.set();thread.join(timeout=2)
        # Status filter in heartbeat prevents late update after stop.
        from .qualification_db056z import write
        write(lambda: MaintenanceRun.objects.filter(pk=row.pk,status='running').update(status='finished',finished_at=timezone.now()))

def status(worker,now):
    if not worker:return {'state':'not_recorded','age_seconds':None}
    row=MaintenanceRun.objects.filter(task=TASK,started_at__gte=worker.started_at,details__worker_id=worker.pk).order_by('-pk').first()
    if not row:return {'state':'not_measured','age_seconds':None}
    from django.utils.dateparse import parse_datetime
    try:point=parse_datetime(row.details['heartbeat_at'])
    except (TypeError,ValueError,KeyError):point=None
    if not point or timezone.is_naive(point) or point>now:return {'state':'not_measured','age_seconds':None}
    age=int((now-point).total_seconds())
    return {'state':'finished' if worker.finished_at else 'heartbeat_recent' if age<=180 else 'heartbeat_stale_or_db_unavailable','age_seconds':age}
