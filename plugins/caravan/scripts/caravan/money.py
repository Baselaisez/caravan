"""Money as integers in the smallest currency unit, formatting and exact cost split."""
import json
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

_DATA = Path(__file__).parent / "data" / "currencies.json"
_SEPARATORS = {  # lang -> (group, decimal)
    "en": (",", "."),
    "tr": (".", ","),
    "ru": ("\u00a0", ","),
}
_CURRENCIES = None


class UnknownCurrency(ValueError):
    pass


def _currencies():
    global _CURRENCIES
    if _CURRENCIES is None:
        with open(_DATA, encoding="utf-8") as f:
            _CURRENCIES = json.load(f)
    return _CURRENCIES


def exponent(currency):
    try:
        return int(_currencies()[currency]["exponent"])
    except KeyError:
        raise UnknownCurrency("unknown currency: %r" % (currency,))


def to_minor(value, currency):
    exp = exponent(currency)
    scaled = Decimal(value) * (Decimal(10) ** exp)
    if scaled != scaled.to_integral_value():
        raise ValueError("%s has more than %d decimals for %s" % (value, exp, currency))
    return int(scaled)


def line_minor(qty, unit_price, currency):
    exp = exponent(currency)
    scaled = Decimal(qty) * Decimal(unit_price) * (Decimal(10) ** exp)
    return int(scaled.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def allocate(total_minor, weights):
    if not weights or any(Decimal(w) < 0 for w in weights) or sum(Decimal(w) for w in weights) <= 0:
        raise ValueError("weights must be non-negative with a positive sum")
    fw = [Fraction(Decimal(w)) for w in weights]
    whole = sum(fw)
    exact = [Fraction(total_minor) * w / whole for w in fw]
    shares = [int(e.numerator // e.denominator) for e in exact]
    left = total_minor - sum(shares)
    order = sorted(range(len(fw)), key=lambda i: (-(exact[i] - shares[i]), i))
    for i in order[:left]:
        shares[i] += 1
    return shares


def format_number(value, places, lang):
    if lang not in _SEPARATORS:
        raise ValueError("unknown language: %r" % (lang,))
    group, dec = _SEPARATORS[lang]
    q = Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = "{:,.{p}f}".format(q, p=places)
    return text.replace(",", "\0").replace(".", dec).replace("\0", group)


def format_minor(minor, currency, lang):
    exp = exponent(currency)
    return format_number(Decimal(minor).scaleb(-exp), exp, lang)
