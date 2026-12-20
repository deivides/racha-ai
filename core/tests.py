'''Backend tests: pix payload, money parsing, balances, settlements, models.

No view-rendering tests here (templates are built in parallel by the frontend).
'''
import base64

from django.test import Client, TestCase

from core import pix, services
from core.models import Expense, Group, Member, Payment

GOLDEN_KEY = '7f9c24e6-54a1-4b07-8b7c-3d2b1a9e5f4a'
GOLDEN_PAYLOAD = (
    '00020126580014br.gov.bcb.pix01367f9c24e6-54a1-4b07-8b7c-3d2b1a9e5f4a'
    '5204000053039865406150.005802BR5913FULANO DE TAL6008BRASILIA'
    '62120508RACHA1236304BF0F'
)


class PixPayloadTests(TestCase):
    def test_crc16_check_value(self):
        # (a) CRC-16/CCITT-FALSE check value.
        self.assertEqual(pix.crc16_ccitt_false('123456789'), '29B1')

    def test_golden_vector_byte_a_byte(self):
        # (b) Golden vector from A-tecnico.md, validated against copiaecola.
        payload = pix.pix_payload(
            GOLDEN_KEY, 'FULANO DE TAL', 'BRASILIA', 'RACHA123', 15000
        )
        self.assertEqual(payload, GOLDEN_PAYLOAD)

    def test_ascii_fold(self):
        # (d) NFKD -> ASCII -> upper, collapsed spaces.
        self.assertEqual(pix.ascii_fold('São Paulo'), 'SAO PAULO')
        self.assertEqual(pix.ascii_fold('  josé   ribeiro '), 'JOSE RIBEIRO')

    def test_payload_strips_accents(self):
        # (d) 'José Ribeiro' never reaches the payload accented.
        payload = pix.pix_payload(
            'email@exemplo.com', 'José Ribeiro', 'São José', 'TX1', 500
        )
        self.assertIn('JOSE RIBEIRO', payload)
        for accented in 'áàâãéêíóôõúüçÁÉÍÓÚÃÕÇ':
            self.assertNotIn(accented, payload)

    def test_txid_for(self):
        group = Group.objects.create(name='X')
        self.assertEqual(pix.txid_for(group, 3, 7), f'RA{group.id}D3P7')
        self.assertLessEqual(len(pix.txid_for(group, 999999, 999999)), 25)

    def test_qr_data_uri_is_png(self):
        uri = pix.qr_data_uri(GOLDEN_PAYLOAD)
        self.assertTrue(uri.startswith('data:image/png;base64,'))
        raw = base64.b64decode(uri.split(',', 1)[1])
        self.assertEqual(raw[:8], b'\x89PNG\r\n\x1a\n')

    def test_payload_rejects_bad_amount(self):
        with self.assertRaises(ValueError):
            pix.pix_payload(GOLDEN_KEY, 'FULANO', 'BRASILIA', 'TX', 0)


class ParseAmountTests(TestCase):
    def test_valid_variants(self):
        # (c) Comma, dot, short decimals, currency prefix, thousands.
        cases = {
            '12,50': 1250,
            '12.50': 1250,
            '12,5': 1250,
            'R$ 12,50': 1250,
            'R$12,5': 1250,
            '12': 1200,
            '1.234,56': 123456,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(services.parse_amount_cents(text), expected)

    def test_invalid_returns_none(self):
        # (c) Garbage, empty, zero and negatives never produce money.
        for text in ('', '   ', 'abc', '0', '-5', 'R$ -1', '12,50x', '1.2.3', None):
            with self.subTest(text=text):
                self.assertIsNone(services.parse_amount_cents(text))

    def test_upper_bound(self):
        self.assertEqual(services.parse_amount_cents('1000000,00'), 100_000_000)
        self.assertIsNone(services.parse_amount_cents('1000000,01'))


class BalanceTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name='Casa Dublin')
        self.m1 = Member.objects.create(group=self.group, name='Ana')
        self.m2 = Member.objects.create(group=self.group, name='Bia')
        self.m3 = Member.objects.create(group=self.group, name='Caio')

    def test_split_with_remainder(self):
        # (e) 100 cents paid by m1 among 3 members: 33 each, payer absorbs 1.
        Expense.objects.create(
            group=self.group, description='Pizza', amount_cents=100, paid_by=self.m1
        )
        net = services.balances(self.group)
        self.assertEqual(net[self.m1.id], 66)
        self.assertEqual(net[self.m2.id], -33)
        self.assertEqual(net[self.m3.id], -33)
        self.assertEqual(sum(net.values()), 0)

    def test_new_member_joins_old_expenses(self):
        # Documented v1 simplification: headcount is always the current one.
        Expense.objects.create(
            group=self.group, description='Bar', amount_cents=100, paid_by=self.m1
        )
        Member.objects.create(group=self.group, name='Duda')
        net = services.balances(self.group)
        self.assertEqual(net[self.m1.id], 75)
        self.assertEqual(sorted(net.values()), [-25, -25, -25, 75])


class SettlementTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name='Churrasco')
        self.m1 = Member.objects.create(group=self.group, name='Ana')
        self.m2 = Member.objects.create(group=self.group, name='Bia')
        self.m3 = Member.objects.create(group=self.group, name='Caio')
        self.m4 = Member.objects.create(group=self.group, name='Duda')
        Expense.objects.create(
            group=self.group, description='Carne', amount_cents=120, paid_by=self.m1
        )
        Expense.objects.create(
            group=self.group, description='Refri', amount_cents=30, paid_by=self.m2
        )

    def test_minimal_transfer_plan(self):
        # (f) Nets: m1 +83, m2 -9, m3 -37, m4 -37 -> exactly 3 transfers
        # (n - 1, the known minimum for 4 unbalanced members).
        plan = services.settlements(self.group)
        got = [
            (s['from_member'].id, s['to_member'].id, s['amount_cents'])
            for s in plan
        ]
        self.assertEqual(
            got,
            [
                (self.m3.id, self.m1.id, 37),
                (self.m4.id, self.m1.id, 37),
                (self.m2.id, self.m1.id, 9),
            ],
        )


class PaymentFlowTests(TestCase):
    def setUp(self):
        self.group = Group.objects.create(name='Viagem')
        self.m1 = Member.objects.create(group=self.group, name='Ana')
        self.m2 = Member.objects.create(group=self.group, name='Bia')

    def test_payment_adjusts_balances_and_clears_settlement(self):
        # (g) Registering the transfer zeroes balances and empties the plan.
        Expense.objects.create(
            group=self.group, description='Gasolina', amount_cents=100, paid_by=self.m1
        )
        plan = services.settlements(self.group)
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]['from_member'].id, self.m2.id)
        self.assertEqual(plan[0]['to_member'].id, self.m1.id)
        self.assertEqual(plan[0]['amount_cents'], 50)

        Payment.objects.create(
            group=self.group, from_member=self.m2, to_member=self.m1, amount_cents=50
        )
        net = services.balances(self.group)
        self.assertEqual(net[self.m1.id], 0)
        self.assertEqual(net[self.m2.id], 0)
        self.assertEqual(services.settlements(self.group), [])


class ModelTests(TestCase):
    def test_group_token_generated_and_unique(self):
        g1 = Group.objects.create(name='A')
        g2 = Group.objects.create(name='B')
        self.assertNotEqual(g1.token, g2.token)
        self.assertTrue(1 <= len(g1.token) <= 24)

    def test_member_ordering_by_id(self):
        group = Group.objects.create(name='Ordem')
        for name in ('Zeca', 'Ana', 'Mia'):
            Member.objects.create(group=group, name=name)
        self.assertEqual(
            [m.name for m in group.members.all()], ['Zeca', 'Ana', 'Mia']
        )


class JudgeRegressionTests(TestCase):
    '''Regressions for the independent reviewer findings (2026-12-20).

    Templates exist by now, so smoke via test Client is fair game.
    '''

    def test_payment_overflow_is_ignored(self):
        # Huge bigint must never hit the DB (was OverflowError -> 500).
        group = Group.objects.create(name='Judge')
        m1 = Member.objects.create(group=group, name='Ana')
        m2 = Member.objects.create(group=group, name='Bia')
        client = Client()
        resp = client.post(
            f'/g/{group.token}/pagar/',
            {
                'from_member': m2.id,
                'to_member': m1.id,
                'amount_cents': '1' + '0' * 30,
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Payment.objects.count(), 0)

    def test_payment_above_cap_is_ignored(self):
        group = Group.objects.create(name='Judge')
        m1 = Member.objects.create(group=group, name='Ana')
        m2 = Member.objects.create(group=group, name='Bia')
        client = Client()
        resp = client.post(
            f'/g/{group.token}/pagar/',
            {
                'from_member': m2.id,
                'to_member': m1.id,
                'amount_cents': services.MAX_AMOUNT_CENTS + 1,
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Payment.objects.count(), 0)

    def test_pix_page_degrades_on_non_ascii_name(self):
        # '日本語' folds to empty ASCII -> page renders, no 500, no QR.
        group = Group.objects.create(name='Judge')
        member = Member.objects.create(
            group=group, name='日本語', pix_key='x@y.z'
        )
        client = Client()
        resp = client.get(
            f'/g/{group.token}/pix/?to={member.id}&from=0&amount=5000'
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'data:image/png;base64,')

    def test_member_name_truncated_to_model_limit(self):
        # Long names are truncated in the view (Postgres would 500).
        group = Group.objects.create(name='Judge')
        client = Client()
        resp = client.post(f'/g/{group.token}/membro/', {'name': 'a' * 200})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(group.members.last().name, 'a' * 80)
