"""Privacy-minimized destination binding for manual withdrawals.

No account numbers or bank login information are stored. The owner must
independently verify the beneficiary in a secure bank/support workflow.
A dedicated secret prevents offline enumeration of account numbers.
"""
import hashlib
import hmac
import re


def destination(secret, user_id, bank_code, account_number):
    if not isinstance(secret, str) or len(secret.encode()) < 32:
        raise ValueError('Payout destination verification is not configured.')
    if not isinstance(bank_code, str) or not re.fullmatch(r'[0-9]{3,6}', bank_code):
        raise ValueError('Enter the numeric Nigerian bank code.')
    if not isinstance(account_number, str) or not re.fullmatch(r'[0-9]{10}', account_number):
        raise ValueError('Enter a ten-digit account number.')
    message=f'cw-student-payout-v1:{user_id}:{bank_code}:{account_number}'
    return hmac.new(secret.encode(),message.encode(),hashlib.sha256).hexdigest(),account_number[-4:]


def matches(expected, secret, user_id, bank_code, account_number):
    actual,_=destination(secret,user_id,bank_code,account_number)
    return isinstance(expected,str) and len(expected)==64 and hmac.compare_digest(expected,actual)


def remaining_commission(reward, gross, reversed_amount):
    """Prorate against cumulative confirmed refunds, round down to kobo.

    Invalid/over-refunded evidence fails closed. Original accrual is immutable.
    """
    if any(type(v) is not int or v<0 for v in (reward,gross,reversed_amount)) or gross==0 or reward>gross or reversed_amount>gross:
        return 0
    return reward*(gross-reversed_amount)//gross
