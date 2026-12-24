"""Portable long-lived recruitment service. Existing writer lock remains authoritative."""
import os, signal, threading
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, connections

class Command(BaseCommand):
    help='Run recurring autonomous recruitment ticks on Linux or Windows without Task Scheduler.'
    def add_arguments(self,p):
        p.add_argument('--interval',type=int,default=int(os.getenv('CW_WORKER_INTERVAL','300')))
        p.add_argument('--request-budget',type=int,default=int(os.getenv('CW_WORKER_REQUEST_BUDGET','60')))
        p.add_argument('--once',action='store_true')
    def handle(self,*args,**opts):
        interval=opts['interval'];budget=opts['request_budget']
        if not 60<=interval<=3600 or not 1<=budget<=100:raise CommandError('Invalid bounded worker configuration')
        if os.getenv('CW_RECRUITMENT_ENABLED','0')!='1':raise CommandError('Recruitment disabled; configure CW_RECRUITMENT_ENABLED explicitly')
        stopping=threading.Event()
        def stop(*_):stopping.set()
        for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stop)
        failures=0
        while not stopping.is_set():
            close_old_connections()
            try:
                call_command('gigs_autonomous042',request_budget=budget,stdout=self.stdout)
                failures=0
            except Exception as exc:
                failures+=1;self.stderr.write('Recruitment tick failed: '+type(exc).__name__)
                if opts['once']:raise CommandError('Recruitment tick failed') from None
            finally:connections.close_all()
            if opts['once']:return
            stopping.wait(min(1800, max(interval,60*2**min(failures,5))) if failures else interval)
