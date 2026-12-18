"""Amount in words (English, Turkish, Russian) for proformas and invoices.

A currency without words raises WordsUnavailable; the engine never guesses a word.
"""
from . import money

MAX_MAJOR = 999999999999


class WordsUnavailable(ValueError):
    pass


# ---------------------------------------------------------------- English
_EN_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
            "seventeen", "eighteen", "nineteen"]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_EN_SCALES = ["", "thousand", "million", "billion"]


def _en_below_1000(n):
    parts = []
    if n >= 100:
        parts.append(_EN_ONES[n // 100] + " hundred")
        n %= 100
    if n >= 20:
        word = _EN_TENS[n // 10]
        if n % 10:
            word += "-" + _EN_ONES[n % 10]
        parts.append(word)
    elif n > 0:
        parts.append(_EN_ONES[n])
    return " ".join(parts)


def _en_number(n):
    if n == 0:
        return "zero"
    parts = []
    for i in range(len(_EN_SCALES) - 1, -1, -1):
        group = (n // 1000 ** i) % 1000
        if group:
            text = _en_below_1000(group)
            parts.append(text + (" " + _EN_SCALES[i] if _EN_SCALES[i] else ""))
    return " ".join(parts)


def _en(major, minor, w):
    major_noun = w["major"][0] if major == 1 else w["major"][1]
    minor_noun = w["minor"][0] if minor == 1 else w["minor"][1]
    return "%s %s and %02d %s" % (_cap(_en_number(major)), major_noun, minor, minor_noun)


# ---------------------------------------------------------------- Turkish
_TR_ONES = ["sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TR_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_TR_SCALES = ["", "bin", "milyon", "milyar"]


def _tr_below_1000(n):
    parts = []
    h = n // 100
    if h:
        parts.append(("" if h == 1 else _TR_ONES[h] + " ") + "yüz")
    t = (n % 100) // 10
    if t:
        parts.append(_TR_TENS[t])
    o = n % 10
    if o:
        parts.append(_TR_ONES[o])
    return " ".join(parts)


def _tr_number(n):
    if n == 0:
        return "sıfır"
    parts = []
    for i in range(len(_TR_SCALES) - 1, -1, -1):
        group = (n // 1000 ** i) % 1000
        if not group:
            continue
        if i == 1 and group == 1:
            parts.append("bin")  # "bin", never "bir bin"
        else:
            text = _tr_below_1000(group)
            parts.append(text + (" " + _TR_SCALES[i] if _TR_SCALES[i] else ""))
    return " ".join(parts)


def _tr(major, minor, w):
    return "Yalnız %s %s %02d %s" % (_tr_number(major), w["major"], minor, w["minor"])


# ---------------------------------------------------------------- Russian
_RU_ONES = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять",
            "десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
            "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
_RU_ONE_TWO = {"m": ("один", "два"), "f": ("одна", "две"), "n": ("одно", "два")}
_RU_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
            "восемьдесят", "девяносто"]
_RU_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
                "восемьсот", "девятьсот"]
# scale -> (forms one/few/many, gender); thousands are feminine
_RU_SCALES = [None,
              (("тысяча", "тысячи", "тысяч"), "f"),
              (("миллион", "миллиона", "миллионов"), "m"),
              (("миллиард", "миллиарда", "миллиардов"), "m")]


def _ru_form(n, forms):
    """Pick the noun form from the last two digits (11-14 -> many)."""
    if 11 <= n % 100 <= 14:
        return forms[2]
    last = n % 10
    if last == 1:
        return forms[0]
    if 2 <= last <= 4:
        return forms[1]
    return forms[2]


def _ru_below_1000(n, gender):
    parts = []
    if n >= 100:
        parts.append(_RU_HUNDREDS[n // 100])
        n %= 100
    if n >= 20:
        parts.append(_RU_TENS[n // 10])
        n %= 10
    if n == 1:
        parts.append(_RU_ONE_TWO[gender][0])
    elif n == 2:
        parts.append(_RU_ONE_TWO[gender][1])
    elif n > 0:
        parts.append(_RU_ONES[n])
    return " ".join(parts)


def _ru_number(n, gender):
    if n == 0:
        return "ноль"
    parts = []
    for i in range(len(_RU_SCALES) - 1, -1, -1):
        group = (n // 1000 ** i) % 1000
        if not group:
            continue
        if i == 0:
            parts.append(_ru_below_1000(group, gender))
        else:
            forms, g = _RU_SCALES[i]
            parts.append(_ru_below_1000(group, g) + " " + _ru_form(group, forms))
    return " ".join(parts)


def _ru(major, minor, w):
    return "%s %s %02d %s" % (
        _cap(_ru_number(major, w["major_gender"])), _ru_form(major, w["major"]),
        minor, _ru_form(minor, w["minor"]))


# ---------------------------------------------------------------- public
def _cap(text):
    return text[:1].upper() + text[1:]


_RENDER = {"en": _en, "tr": _tr, "ru": _ru}


def amount_in_words(minor, currency, lang):
    """Write an amount (integer minor units) in words, e.g. for a "Say: ..." line."""
    exp = money.exponent(currency)  # raises UnknownCurrency
    if lang not in _RENDER:
        raise WordsUnavailable("no amount in words for language %r" % (lang,))
    entry = money._currencies()[currency].get("words", {}).get(lang)
    if entry is None:
        raise WordsUnavailable("no %s words for currency %s" % (lang, currency))
    if exp != 2:
        raise WordsUnavailable("words need two minor digits; %s has exponent %d" % (currency, exp))
    if isinstance(minor, bool) or not isinstance(minor, int):
        raise TypeError("minor must be an int, got %r" % (minor,))
    if minor < 0:
        raise ValueError("a negative amount is never written in words")
    major, cents = divmod(minor, 100)
    if major > MAX_MAJOR:
        raise ValueError("amount too large for words (max %d major units)" % MAX_MAJOR)
    return _RENDER[lang](major, cents, entry)
