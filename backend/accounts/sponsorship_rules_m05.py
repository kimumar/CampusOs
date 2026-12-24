"""Pure sponsorship validation; terms must be explicitly approved per agreement."""
import calendar


def contract_total(seats, unit_kobo):
    if type(seats) is not int or not 1 <= seats <= 1000:
        raise ValueError('Seat count must be 1–1000')
    if type(unit_kobo) is not int or not 1 <= unit_kobo <= 100_000_000:
        raise ValueError('Positive approved unit price in kobo required')
    return seats * unit_kobo


def monthly_end(start):
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError('Aware start required')
    y, m = start.year + (start.month == 12), start.month % 12 + 1
    return start.replace(year=y, month=m, day=min(start.day, calendar.monthrange(y, m)[1]))


def funding_lines(expected, received):
    if type(expected) is not int or expected <= 0 or type(received) is not int or received != expected:
        raise ValueError('Exact independently matched NGN credit required')
    return [('bank', received, 0), ('deferred_revenue', 0, received)]


def can_allocate(*, active, verified, staff, scope_matches, starts, ends, now, used, capacity, other_access, unresolved):
    return (active is True and verified is True and staff is False and scope_matches is True
            and starts is not None and ends is not None and starts <= now < ends
            and type(used) is int and type(capacity) is int and 0 <= used < capacity
            and other_access is False and unresolved is False)


def unused_refund_lines(expected, original, debit):
    if any(type(v) is not int for v in (expected,original,debit)) or expected<=0 or original!=expected or debit!=-expected:raise ValueError('Exact full advance return required')
    return [('deferred_revenue',expected,0),('bank',0,expected)]


def unused_partial_return_lines(total,previous,bank_debit):
    if any(type(x) is not int for x in (total,previous,bank_debit)) or total<=0 or not 0<=previous<total or not 0<-bank_debit<=total-previous:raise ValueError('Return exceeds unused unreturned advance')
    return [('deferred_revenue',-bank_debit,0),('bank',0,-bank_debit)]


def provider_funding_lines(expected,gross,fee,net):
    """Full sponsorship face value, actual standalone net credit and processing fee."""
    if any(type(x) is not int for x in (expected,gross,fee,net)) or expected<=0 or gross!=expected or not 0<=fee<gross or net!=gross-fee:
        raise ValueError('Exact full sponsorship gross, fee and net credit required')
    lines=[('bank',net,0),('deferred_revenue',0,gross)]
    if fee:lines.append(('processing_expense',fee,0))
    return lines
