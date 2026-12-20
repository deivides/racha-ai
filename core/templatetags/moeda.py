'''Template filter: integer cents -> "R$ 12,34".'''
from django import template

register = template.Library()


def _format(cents):
    sign = '-' if cents < 0 else ''
    cents = abs(int(cents))
    reais, resto = divmod(cents, 100)
    grouped = f'{reais:,}'.replace(',', '.')
    return f'{sign}R$ {grouped},{resto:02d}'


@register.filter
def moeda(cents):
    '''1250 -> "R$ 12,50"; -1250 -> "-R$ 12,50".'''
    try:
        return _format(int(cents))
    except (TypeError, ValueError):
        return 'R$ 0,00'
