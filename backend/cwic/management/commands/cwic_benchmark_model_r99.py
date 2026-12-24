"""Retired legacy benchmark command. Qwen3.5-4B uses the isolated R187 harness."""
from django.core.management.base import BaseCommand, CommandError

class Command(BaseCommand):
    help = 'Retired legacy model benchmark; use the isolated Qwen3.5-4B replacement benchmark.'

    def handle(self, *args, **options):
        raise CommandError('Legacy model benchmark retired. Use scripts/replacement_benchmark_r187.py with independently reviewed Qwen3.5-4B staging evidence.')
