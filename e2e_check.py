'''Real-HTTP E2E against the running dev server (127.0.0.1:8010).

Full product flow: create group -> add members -> add expense ->
balances/settlements -> PIX page (QR + copia-e-cola) -> mark paid.
Exercises real routing, middleware, CSRF round-trips and PRG redirects.
Run: .venv/bin/python e2e_check.py  (server must be running)
'''
import http.cookiejar
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django  # noqa: E402

django.setup()
from core.pix import crc16_ccitt_false  # noqa: E402

import html as htmlmod  # noqa: E402

BASE = 'http://127.0.0.1:8010'
PASS = 0
FAIL = 0


def check(name, condition, detail=''):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f'[PASS] {name} {detail}')
    else:
        FAIL += 1
        print(f'[FAIL] {name} {detail}')
    return condition


def status(resp):
    return getattr(resp, 'status', None) or getattr(resp, 'code', None)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    '''Disable auto-follow so PRG 302s can be asserted explicitly.'''

    def redirect_request(self, *args, **kwargs):
        return None


def main():
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        NoRedirect, urllib.request.HTTPCookieProcessor(jar)
    )

    def get(path):
        try:
            return opener.open(BASE + path, timeout=10)
        except urllib.error.HTTPError as err:
            return err

    def post(path, data):
        body = urllib.parse.urlencode(data).encode()
        try:
            return opener.open(BASE + path, body, timeout=10)
        except urllib.error.HTTPError as err:
            return err

    def csrf_from(page):
        found = re.search(r"csrfmiddlewaretoken' value='([^']+)'", page)
        if not found:
            found = re.search(r'csrfmiddlewaretoken" value="([^"]+)"', page)
        return found.group(1) if found else ''

    # -- 1. landing --------------------------------------------------
    resp = get('/')
    page = resp.read().decode()
    check('landing GET 200', status(resp) == 200)
    check('landing render: Racha Ai', 'Racha A' in page)
    check('landing form + csrf', 'group_name' in page and csrf_from(page))

    token = csrf_from(page)
    resp = post('/', {
        'csrfmiddlewaretoken': token,
        'group_name': 'Familia Oliveira E2E',
        'member_name': 'Deivide',
        'pix_key': 'deivide@racha.app',
    })
    check('create group PRG 302', status(resp) == 302)
    group_path = resp.headers.get('Location', '')
    check('redirect to /g/<token>/', bool(re.match(r'/g/[\w-]+/$', group_path)), group_path)

    # -- 2. group page ------------------------------------------------
    resp = get(group_path)
    page = resp.read().decode()
    token = csrf_from(page)
    check('group GET 200', status(resp) == 200)
    check('share bar', 'id="share-url"' in page)
    check('whatsapp share', 'wa.me' in page)
    check('whoami selector', 'quem-sou' in page)
    check('htmx live partial', 'hx-get' in page and 'every 5s' in page)
    check(
        'scripts tailwind+htmx',
        'cdn.tailwindcss.com' in page and 'htmx.org@2.0.9' in page,
    )

    # -- 3. members ----------------------------------------------------
    resp = post(group_path + 'membro/', {
        'csrfmiddlewaretoken': token, 'name': 'Mamae', 'pix_key': 'mamae@racha.app',
    })
    check('member add PRG 302', status(resp) == 302)
    post(group_path + 'membro/', {
        'csrfmiddlewaretoken': token, 'name': 'Tio Ze', 'pix_key': '',
    })

    # -- 4. expense #1: R$ 150,00 paid by Deivide ----------------------
    page = get(group_path).read().decode()
    token = csrf_from(page)
    ids = dict(re.findall(r'<option value="(\d+)">([^<]+)</option>', page))
    deivide_id = next(k for k, v in ids.items() if v == 'Deivide')
    mamae_id = next(k for k, v in ids.items() if v == 'Mamae')
    ze_id = next(k for k, v in ids.items() if v == 'Tio Ze')

    resp = post(group_path + 'despesa/', {
        'csrfmiddlewaretoken': token,
        'description': 'Mercado da semana',
        'amount': '150,00',
        'paid_by': deivide_id,
    })
    check('expense add PRG 302', status(resp) == 302)

    # invalid amount must be silently ignored (no crash, no row)
    resp = post(group_path + 'despesa/', {
        'csrfmiddlewaretoken': token,
        'description': 'lixo',
        'amount': 'abc',
        'paid_by': deivide_id,
    })
    check('invalid amount ignored', status(resp) == 302)

    page = get(group_path).read().decode()
    check('chips: Deivide +R$ 100,00', re.search(r'Deivide\s+R\$\s*100,00', page))
    check('chips: negativos -R$ 50,00', re.search(r'-R\$\s*50,00', page))

    # -- 4b. expense #2: R$ 90,00 paid by Zé (member without pix key) ---
    resp = post(group_path + 'despesa/', {
        'csrfmiddlewaretoken': token,
        'description': 'Pizza',
        'amount': '90,00',
        'paid_by': ze_id,
    })
    check('expense 2 PRG 302', status(resp) == 302)

    # nets: Deivide +70,00 | Mamãe -80,00 | Zé +10,00
    page = get(group_path).read().decode()
    token = csrf_from(page)
    links = [
        htmlmod.unescape(link)
        for link in re.findall(r'href="(/g/[^"]+/pix/\?[^"]+)"', page)
    ]
    check('settlements: 2 links PIX', len(links) == 2, str(links))
    # receiver (creditor) = 'to'; debtor = 'from'
    deivide_link = next(link for link in links if f'to={deivide_id}' in link)
    ze_link = next(link for link in links if f'to={ze_id}' in link)

    # -- 5. PIX pages ---------------------------------------------------
    page = get(ze_link).read().decode()
    check('pix empty state (sem chave)', 'ainda n' in page or 'ainda não' in page)
    check('empty state: sem QR', 'data:image/png' not in page)

    page = get(deivide_link).read().decode()
    check('pix title', re.search(r'Pague\s+R\$\s*70,00\s+para\s+Deivide', page))
    check('QR data-uri PNG', 'data:image/png;base64,' in page)
    found = re.search(r'id="pix-str"[^>]*value="([^"]+)"', page)
    payload = found.group(1) if found else ''
    check('copia-e-cola extraido', bool(payload))
    print('  payload:', payload)

    check('payload comeca 00020126', payload.startswith('00020126'))
    check('GUI minuscula br.gov.bcb.pix', 'br.gov.bcb.pix' in payload)
    check('valor 70.00 (campo 54)', '540570.00' in payload)
    check(
        'txid RA<grupo>D<de>P<para>',
        bool(re.search(r'62\d{2}05\d{2}RA\d+D\d+P\d+', payload)),
    )
    check('CRC16 final 4 hex', bool(re.fullmatch(r'[0-9A-F]{4}', payload[-4:])))
    check(
        'CRC16 recalculado bate',
        crc16_ccitt_false(payload[:-4]) == payload[-4:],
        payload[-4:],
    )

    # -- 6. mark paid: Mamãe -> Deivide R$ 70,00 -------------------------
    page = get(group_path).read().decode()
    token = csrf_from(page)
    forms = re.findall(r'<form[^>]*action="[^"]*pagar/"[^>]*>[\s\S]*?</form>', page)
    target = None
    for form_html in forms:
        hiddens = {}
        for tag in re.findall(r'<input[^>]*>', form_html):
            attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
            if 'name' in attrs:
                hiddens[attrs['name']] = attrs.get('value', '')
        if (
            hiddens.get('from_member') == mamae_id
            and hiddens.get('to_member') == deivide_id
        ):
            target = hiddens
            break
    check('form Ja paguei encontrado', target is not None)
    if target:
        resp = post(group_path + 'pagar/', {
            'csrfmiddlewaretoken': token,
            'from_member': target['from_member'],
            'to_member': target['to_member'],
            'amount_cents': target['amount_cents'],
        })
        check('payment PRG 302', status(resp) == 302)

    # nets now: Deivide 0 | Mamãe -10,00 | Zé +10,00 -> 1 settlement (Ze)
    page = get(group_path).read().decode()
    links_after = re.findall(r'href="(/g/[^"]+/pix/\?[^"]+)"', page)
    check('settlements caiu pra 1', len(links_after) == 1)
    if links_after:
        check('link restante e pro Ze', f'to={ze_id}' in links_after[0])
    check('Deivide zerado', re.search(r'Deivide\s+R\$\s*0,00', page))
    check('Mamae agora -R$ 10,00', re.search(r'Mamae\s+-R\$\s*10,00', page))

    # -- 7. misc ---------------------------------------------------------
    resp = get('/g/token-inexistente-xpto/')
    check('token invalido -> 404', status(resp) == 404)

    print(f'\nRESULTADO E2E: {PASS} pass, {FAIL} fail')
    sys.exit(1 if FAIL else 0)


if __name__ == '__main__':
    main()
