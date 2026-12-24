"""Pure fail-closed role limit; no historical role assumptions."""
def eligible_grants(rows):
    if len(rows)>3 or len({r[1] for r in rows})!=len(rows) or len({r[0] for r in rows})!=len(rows):return []
    if sum(r[2]=='principal' for r in rows)!=1 or sum(r[2]=='delegate' for r in rows)>2 or any(r[2] not in ('principal','delegate') for r in rows):return []
    return [r[0] for r in rows]
