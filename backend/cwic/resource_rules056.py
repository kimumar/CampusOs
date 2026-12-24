"""Read-only cgroup v2 and queue metrics. Unknown is not zero."""
from pathlib import Path


def integer(value):
    try:
        n = int(value)
        return n if n >= 0 else None
    except (ValueError, TypeError):
        return None


def cgroup_metrics(root=Path('/sys/fs/cgroup')):
    # Container runtimes commonly mount their own cgroup at this root. On a host
    # this may be the root cgroup, not the application's effective resource scope.
    root = Path(root)
    def read(name):
        try:
            with (root / name).open(encoding='ascii') as stream:
                return stream.read(4096).strip()
        except (OSError, UnicodeError):
            return ''
    current = integer(read('memory.current'))
    limit = integer(read('memory.max'))
    quota = read('cpu.max').split()
    q, p = (integer(quota[0]), integer(quota[1])) if len(quota) == 2 else (None, None)
    return {'cgroup_memory_current_mib': current // 1048576 if current is not None else None,
            'cgroup_memory_limit_mib': limit // 1048576 if limit is not None else None,
            'cgroup_memory_limit_percent': round(100 * current / limit, 1) if current is not None and limit else None,
            'cgroup_cpu_quota_cores': round(q / p, 2) if q is not None and p else None,
            'cgroup_pids_current': integer(read('pids.current')),
            'cgroup_pids_limit': integer(read('pids.max'))}
