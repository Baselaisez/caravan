"""Incoterms 2020 seller-cost table and the sea-only warning.

Facts only: which cost components each rule puts on the seller, and whether a
rule is sea-only. The data lives in data/incoterms.json.
"""
import json
from pathlib import Path

_DATA = Path(__file__).parent / "data" / "incoterms.json"
_MODES = ("sea", "road", "rail", "air", "multimodal")
_TABLE = None


def _load():
    global _TABLE
    if _TABLE is None:
        with open(_DATA, encoding="utf-8") as f:
            _TABLE = json.load(f)
    return _TABLE


def _table():
    return _load()["rules"]


def _components():
    return _load()["components"]


def is_rule(rule):
    """True if rule is a known Incoterms 2020 code. Case-sensitive: "cif" is False; send "CIF"."""
    return rule in _table()


def _rule(rule):
    try:
        return _table()[rule]
    except KeyError:
        raise ValueError(f"unknown Incoterms rule: {rule!r}") from None


def includes(rule, component):
    """True if the seller pays the given cost component under rule.

    Raises ValueError for an unknown rule or an unknown component name.
    """
    entry = _rule(rule)
    if component not in _components():
        raise ValueError(f"unknown cost component: {component!r}")
    return component in entry["seller_pays"]


def mode_warnings(rule, mode, place_is_inland):
    """Warnings for using rule with a transport mode and place.

    A sea-only rule warns when the mode is not sea or the place is inland.
    Raises ValueError for an unknown rule or an unknown mode.
    """
    entry = _rule(rule)
    if mode not in _MODES:
        raise ValueError(f"unknown transport mode: {mode!r}")
    if entry["sea_only"] and (mode != "sea" or place_is_inland):
        return ["W_SEA_RULE_INLAND"]
    return []
