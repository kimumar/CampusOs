"""Pure projections for currently funded, independently verified achievements.
No transfer, credit or issuance is performed by these functions.
"""
from .business_rules_m09 import integer


def current_reserve(*,required,collected,fee_refund,cap,funded,returned,paid):
    for n in (required,collected,fee_refund,cap,funded,returned,paid):integer(n,0,10**15)
    if required<=0 or collected!=required or fee_refund>required or funded!=cap or returned+paid>funded:
        raise ValueError('Fully funded and reconciled award required')
    # Fee refunds do not consume a separately funded cash reserve. Existing
    # approval routes still reject new awards after fee refunds.
    # Already settled allocations remain part of the total adjudicated amount.
    return funded-returned


def certificate(entry,result,title,issued,protected):
    if result['cancelled'] or entry['campaign']!=result['campaign']:return None
    uid=entry['entrant'];group=entry['group']
    matches=[r for r in result['board'] if r['group']==group and uid in r['positive']]
    if len(matches)!=1:return None
    row=matches[0]
    if protected and not result.get('integrity_verification',{}).get(uid):return None
    winner=uid in result['winners']
    return {'code':'CW-D-'+entry['identity'],'title':title,'rank':row['rank'],'winner':winner,'trophy':winner and row['rank']==1,'issued_at':issued.isoformat()}


def require_league_contributors(result):
    if result['cancelled']:return
    required={u for row in result['board'] for u in row['positive']}
    proof=result.get('integrity_verification',{})
    if any(not proof.get(u) for u in required):raise ValueError('League standings require independently verified contributing scores')
