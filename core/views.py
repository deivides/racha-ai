'''Views for the Racha Aí MVP. PRG: every POST ends in a redirect.'''
from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core import pix, services
from core.models import Expense, Group, Member, Payment


def _to_int(value):
    '''Best-effort int() that never raises; None when not a plain integer.'''
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _balances_list(group):
    net = services.balances(group)
    return [
        {'member': member, 'cents': net[member.id]}
        for member in group.members.all()
    ]


def landing(request):
    if request.method != 'POST':
        return render(request, 'landing.html', {})
    group_name = (request.POST.get('group_name') or '').strip()[:80]
    member_name = (request.POST.get('member_name') or '').strip()[:80]
    pix_key = (request.POST.get('pix_key') or '').strip()[:120]
    if not group_name or not member_name:
        return render(request, 'landing.html', {'error': True})
    group = Group.objects.create(name=group_name)
    Member.objects.create(group=group, name=member_name, pix_key=pix_key)
    return redirect('group_detail', token=group.token)


def group_detail(request, token):
    group = get_object_or_404(Group, token=token)
    context = {
        'group': group,
        'members': group.members.all(),
        'expenses': group.expenses.all(),
        'balances_list': _balances_list(group),
        'settlements': services.settlements(group),
        'share_url': request.build_absolute_uri(
            reverse('group_detail', args=[token])
        ),
    }
    return render(request, 'group.html', context)


def group_balances(request, token):
    group = get_object_or_404(Group, token=token)
    context = {
        'group': group,
        'balances_list': _balances_list(group),
        'settlements': services.settlements(group),
    }
    return render(request, 'partials/_balances.html', context)


def member_add(request, token):
    group = get_object_or_404(Group, token=token)
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()[:80]
        pix_key = (request.POST.get('pix_key') or '').strip()[:120]
        if name:
            Member.objects.create(group=group, name=name, pix_key=pix_key)
    return redirect('group_detail', token=group.token)


def expense_add(request, token):
    group = get_object_or_404(Group, token=token)
    if request.method == 'POST':
        description = (request.POST.get('description') or '').strip()[:200]
        amount_cents = services.parse_amount_cents(request.POST.get('amount'))
        paid_by_id = _to_int(request.POST.get('paid_by'))
        paid_by = group.members.filter(id=paid_by_id).first() if paid_by_id else None
        if description and amount_cents and paid_by:
            Expense.objects.create(
                group=group,
                description=description,
                amount_cents=amount_cents,
                paid_by=paid_by,
            )
    return redirect('group_detail', token=group.token)


def payment_add(request, token):
    group = get_object_or_404(Group, token=token)
    if request.method == 'POST':
        from_id = _to_int(request.POST.get('from_member'))
        to_id = _to_int(request.POST.get('to_member'))
        amount_cents = _to_int(request.POST.get('amount_cents'))
        from_member = group.members.filter(id=from_id).first() if from_id else None
        to_member = group.members.filter(id=to_id).first() if to_id else None
        if (
            from_member
            and to_member
            and from_member.id != to_member.id
            and amount_cents is not None
            and 0 < amount_cents <= services.MAX_AMOUNT_CENTS
        ):
            Payment.objects.create(
                group=group,
                from_member=from_member,
                to_member=to_member,
                amount_cents=amount_cents,
            )
    return redirect('group_detail', token=group.token)


def pix_qr(request, token):
    group = get_object_or_404(Group, token=token)
    receiver_id = _to_int(request.GET.get('to'))
    amount_cents = _to_int(request.GET.get('amount'))
    if not receiver_id or not amount_cents or amount_cents <= 0:
        raise Http404('receiver or amount missing/invalid')
    receiver = get_object_or_404(Member, id=receiver_id, group=group)
    from_id = _to_int(request.GET.get('from')) or 0
    context = {
        'group': group,
        'receiver': receiver,
        'amount_cents': amount_cents,
        'pix_str': None,
        'qr_uri': None,
    }
    if receiver.pix_key:
        try:
            context['pix_str'] = pix.pix_payload(
                receiver.pix_key,
                receiver.name,
                settings.PIX_CITY,
                pix.txid_for(group, from_id, receiver.id),
                amount_cents,
            )
        except ValueError:
            # name/city folds to empty ASCII: degrade gracefully, never 500
            context['pix_str'] = None
        if context['pix_str']:
            context['qr_uri'] = pix.qr_data_uri(context['pix_str'])
    return render(request, 'pix.html', context)
