'''PIX BR Code (copia e cola) payload + QR PNG data-URI.

Base: hand-rolled implementation validated byte-a-byte against the best
available library (research A-tecnico.md §1, golden vector below).
Money is always integer cents; no float/Decimal anywhere.
'''
import base64
import io
import re
import unicodedata

import qrcode


def crc16_ccitt_false(data):
    '''CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) as 4 uppercase hex digits.

    Standard check value: crc16_ccitt_false('123456789') == '29B1'.
    '''
    crc = 0xFFFF
    for byte in data.encode('utf-8'):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if (crc & 0x8000) else (crc << 1)
            crc &= 0xFFFF
    return format(crc, '04X')


def ascii_fold(text):
    '''NFKD -> ASCII -> uppercase, collapsed whitespace, stripped.

    'São Paulo' -> 'SAO PAULO' (BR Code forbids accents in fields 59/60).
    '''
    folded = unicodedata.normalize('NFKD', str(text))
    folded = folded.encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', folded.upper()).strip()


def _tlv(field_id, value):
    '''EMV TLV: field id + 2-digit utf-8 byte length + value.'''
    size = len(value.encode('utf-8'))
    return f'{field_id}{size:02d}{value}'


def _clean_txid(txid):
    '''Keep [A-Za-z0-9], max 25; '***' when empty (per BR Code spec).'''
    cleaned = re.sub(r'[^A-Za-z0-9]', '', txid or '')[:25]
    return cleaned or '***'


def pix_payload(key, receiver_name, city, txid, amount_cents):
    '''Build the PIX 'copia e cola' string from integer cents.'''
    if not isinstance(amount_cents, int) or amount_cents <= 0:
        raise ValueError('amount_cents must be a positive integer')
    name = ascii_fold(receiver_name)[:25]
    city_folded = ascii_fold(city)[:15]
    if not name or not city_folded:
        raise ValueError('receiver_name and city are required')
    merchant = _tlv('00', 'br.gov.bcb.pix') + _tlv('01', key)
    body = (
        _tlv('00', '01')
        + _tlv('26', merchant)
        + _tlv('52', '0000')
        + _tlv('53', '986')
        + _tlv('54', f'{amount_cents // 100}.{amount_cents % 100:02d}')
        + _tlv('58', 'BR')
        + _tlv('59', name)
        + _tlv('60', city_folded)
        + _tlv('62', _tlv('05', _clean_txid(txid)))
    )
    body += '6304'
    return body + crc16_ccitt_false(body)


def txid_for(group, from_id, to_id):
    '''Deterministic per-transfer txid: RA<group.id>D<from>P<to> (alnum, <=25).'''
    return f'RA{group.id}D{from_id}P{to_id}'


def qr_data_uri(payload):
    '''Render the payload as an inline PNG data-URI (no static files, no cleanup).'''
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=4
    )
    qr.add_data(payload)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color='black', back_color='white').save(buf, format='PNG')
    encoded = base64.b64encode(buf.getvalue()).decode('ascii')
    return 'data:image/png;base64,' + encoded
