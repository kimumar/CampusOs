"""Pure, bounded integer-kobo allocation. No payout operations.
A tie occupies consecutive positions. Their combined pools are shared evenly
among tied groups, then among each group's positively scoring eligible members.
Remainder kobo are assigned in stable ascending identifier order, not by speed.
Unused positions and zero-score groups never generate an award.
"""
from itertools import groupby
from .business_rules_m09 import integer


def position_pools(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 10:
        raise ValueError('Supply one to ten position pools')
    pools=[integer(v,0,10**12) for v in value]
    if not pools[0] or any(a<b for a,b in zip(pools,pools[1:])):
        raise ValueError('Position pools must be positive first and nonincreasing')
    if sum(pools)>10**12:raise ValueError('Total prize cap exceeded')
    return pools


def split(amount, ids):
    ids=sorted(ids)
    if not ids or len(ids)!=len(set(ids)):raise ValueError('Invalid prize recipients')
    base,remainder=divmod(amount,len(ids))
    return {uid:base+int(i<remainder) for i,uid in enumerate(ids)}


def allocate(board, pools):
    pools=position_pools(pools)
    if len(board)>1000:raise ValueError('Roster cap exceeded')
    result={};seen=set();groups_seen=set();pos=1
    for rank, tied in groupby(board,key=lambda row:row['rank']):
        rows=list(tied)
        if rank!=pos:raise ValueError('Invalid rank sequence')
        for row in rows:
            members=row['positive']
            if row['group'] in groups_seen or len(members)>row['members'] or len(members)!=len(set(members)) or seen.intersection(members):raise ValueError('Conflicting prize roster')
            groups_seen.add(row['group']);seen.update(members)
        if len(seen)>1000:raise ValueError('Roster cap exceeded')
        occupied=sum(pools[pos-1:pos-1+len(rows)])
        if occupied and rows[0]['numerator']>0:
            if any(row['numerator']<=0 or not row['positive'] for row in rows):raise ValueError('Invalid tied score group')
            by_group=split(occupied,[row['group'] for row in rows])
            for row in rows:
                for uid,amount in split(by_group[row['group']],row['positive']).items():
                    if amount:result[uid]=amount
        pos+=len(rows)
    if sum(result.values())>sum(pools):raise ValueError('Prize cap exceeded')
    return result


def configured_cap(config):
    if 'position_pools' in config:
        if config['cash']!=0:raise ValueError('Cannot combine fixed cash and position pools')
        return sum(position_pools(config['position_pools']))
    return config['cash']*config['limit']


def final_allocations(result):
    if result.get('cancelled'):return {}
    if 'cash_allocations' in result:
        if result['cash']!=0:raise ValueError('Conflicting final prize mode')
        values=result['cash_allocations']
        if not isinstance(values,dict) or set(values)-set(result['winners']):raise ValueError('Invalid final prize allocation')
        return {uid:integer(amount,1,10**12) for uid,amount in values.items()}
    return {uid:result['cash'] for uid in result['winners'] if result['cash']>0}
