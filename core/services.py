'''Domain services: money parsing, balances and the settlement plan.

Money is always integer cents; no float/Decimal anywhere.
'''
import re

MAX_AMOUNT_CENTS = 100_000_000  # R$ 1.000.000,00


def parse_amount_cents(text):
    '''Parse a typed money string into integer cents, or None when invalid.

    Accepts '12,50', '12.50', '12,5', 'R$ 12,50' -> 1250.
    None for empty/invalid/non-positive/above R$ 1 million.
    '''
    if text is None:
        return None
    raw = str(text).strip().upper().replace('R$', '')
    raw = re.sub(r'\s+', '', raw)
    if not raw or not re.fullmatch(r'[\d.,]+', raw):
        return None
    if not any(ch.isdigit() for ch in raw):
        return None
    if ',' in raw and '.' in raw:
        # Mixed separators: the last one is the decimal ('1.234,56').
        if raw.rfind(',') > raw.rfind('.'):
            raw = raw.replace('.', '').replace(',', '.')
        else:
            raw = raw.replace(',', '')
    elif ',' in raw:
        raw = raw.replace(',', '.')
    try:
        if '.' in raw:
            int_part, _, frac_part = raw.partition('.')
            if frac_part and len(frac_part) <= 2:
                cents = int(int_part) * 100 + int(frac_part.ljust(2, '0'))
            else:
                # 3+ digits after a lone separator ('1.234') or trailing ('12.').
                cents = int(int_part + frac_part) * 100
        else:
            cents = int(raw) * 100
    except ValueError:
        return None
    if cents <= 0 or cents > MAX_AMOUNT_CENTS:
        return None
    return cents


def balances(group):
    '''Net cents per member id: paid - owed + settled_out - settled_in.

    Each expense splits equally among ALL current members
    (owed_each = amount_cents // n); the remainder (amount_cents % n)
    is absorbed by the payer. v1 simplification: new members join the
    math of old expenses. A Payment settles debt: it RAISES the payer's
    balance (debt extinguished) and LOWERS the receiver's (credit used).
    '''
    members = list(group.members.all())
    net = {member.id: 0 for member in members}
    if not members:
        return net
    headcount = len(members)
    for expense in group.expenses.all():
        owed_each = expense.amount_cents // headcount
        remainder = expense.amount_cents % headcount
        for member in members:
            net[member.id] -= owed_each
        net[expense.paid_by_id] += expense.amount_cents - remainder
    for payment in group.payments.all():
        net[payment.from_member_id] += payment.amount_cents
        net[payment.to_member_id] -= payment.amount_cents
    return net


def settlements(group):
    '''Greedy two-pointer plan: largest debts pay largest credits (minimal count).

    Debtors by debt DESC, creditors by credit DESC (ties: lower member.id
    first). Final order: (amount_cents DESC, from_member.id ASC).
    '''
    net = balances(group)
    members = list(group.members.all())
    debtors = sorted(
        (m for m in members if net[m.id] < 0),
        key=lambda m: (net[m.id], m.id),
    )
    creditors = sorted(
        (m for m in members if net[m.id] > 0),
        key=lambda m: (-net[m.id], m.id),
    )
    debts = [-net[m.id] for m in debtors]
    credits = [net[m.id] for m in creditors]
    plan = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        transfer = min(debts[i], credits[j])
        plan.append(
            {
                'from_member': debtors[i],
                'to_member': creditors[j],
                'amount_cents': transfer,
            }
        )
        debts[i] -= transfer
        credits[j] -= transfer
        if debts[i] == 0:
            i += 1
        if credits[j] == 0:
            j += 1
    plan.sort(key=lambda item: (-item['amount_cents'], item['from_member'].id))
    return plan
