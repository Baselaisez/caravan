"""The ``origin`` command group: the bill-of-materials record (Task 28a) and the rules-of-origin check (Task 28b).

Caravan checks the rule as the destination pack records it against the data the user gave; it never decides origin."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from . import fx, io_utf8, landed, money, origin_rules, packs, shipment, sheets
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs
from .freight import held
from .issues import Issue

CHECK_DIR = "origin-check"
_PRICE = re.compile(r"[0-9]{1,15}(\.[0-9]{1,8})?", re.ASCII)


def _cmd_bom(args) -> int:
    data_dir = Path(args.data)
    try:
        data = io_utf8.read_json(Path(args.file))
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSON errors are ValueErrors
        raise _Blocked("E_INPUT_INVALID", 'the BOM file "%s" cannot be read as UTF-8 JSON: %s' % (args.file, exc))
    try:
        path = origin_rules.save_bom(data_dir, args.sku, data)
        materials = origin_rules.load_bom(data_dir, args.sku)
    except origin_rules.OriginError as exc:
        raise _Blocked(exc.code, str(exc))
    unknown = [i + 1 for i, m in enumerate(materials) if m.origin == "unknown"]
    return _emit({"sku": args.sku, "file": str(path), "materials": len(materials),
                  "origin_unknown": unknown,
                  "note": "the origin of each material is your own record; Caravan does not decide origin"
                          + ("; materials with unknown origin: %s" % ", ".join(map(str, unknown)) if unknown else "")})


def _rate_table(args, data_dir, as_of, currency, materials):
    """The table that converts a material's currency to the price currency: the given file, else the newest saved one on
    or before ``as_of`` (C20); None when no material needs one."""
    if args.rates:
        try:
            return fx.load_table(Path(args.rates))
        except (fx.RateFileInvalid, OSError, ValueError) as exc:
            raise _Blocked("E_INPUT_INVALID", 'the rate table "%s" cannot be read: %s' % (args.rates, exc))
    foreign = sorted({m.currency for m in materials if m.currency != currency})
    return fx.latest_table(data_dir, foreign[0], currency, as_of) if foreign else None


def _duty_saved(data_dir, s, result, agreement, as_of):
    path = shipment.folder(data_dir, s.id) / "landed-input.json"
    if not path.is_file():
        return None, "the shipment has no landed-cost input (landed-input.json) to take the duty from"
    try:
        data = io_utf8.read_json(path)
        got = origin_rules.duty_saved_in(data, agreement, result["line"], as_of, data_dir=data_dir)
    except (OSError, ValueError, landed.LandedError, packs.PackError) as exc:
        return None, "the landed-cost run did not work: %s" % exc
    if got is None:
        return None, "the duty of line %d is not known, or the pack has no duty row for %s" % (result["line"], agreement)
    return got, None


def _cmd_check(args) -> int:
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang)
    warnings = []
    if not isinstance(args.price, str) or not _PRICE.fullmatch(args.price):
        raise _Blocked("E_INPUT_INVALID", "--price must be a decimal such as 9.05 (digits and one point), got %r" % (args.price,))
    try:
        s = shipment.load(data_dir, args.shipment)
        if not 1 <= args.line <= len(s.lines):
            raise _Blocked("E_INPUT_INVALID", "shipment %s has %d line(s); --line %d is not one of them"
                           % (s.id, len(s.lines), args.line))
        ln = s.lines[args.line - 1]
        if not ln.sku:
            raise _Blocked("E_INPUT_INVALID", "line %d of %s has no SKU; the BOM is kept per SKU" % (ln.no, s.id))
        if not ln.hs_code:
            raise _Blocked("E_INPUT_INVALID", "line %d of %s has no HS code, and the rule is found by it" % (ln.no, s.id))
        try:
            price_minor = money.to_minor(args.price, s.currency)
        except ValueError as exc:
            raise _Blocked("E_INPUT_INVALID", "--price: %s" % exc)
        if price_minor <= 0:
            raise _Blocked("E_INPUT_INVALID", "--price must be above 0")
        materials = origin_rules.load_bom(data_dir, ln.sku)
        pack = packs.load_pack(s.destination, data_dir)
        table = _rate_table(args, data_dir, as_of, s.currency, materials)
        result = origin_rules.check(pack, args.agreement, ln.sku, ln.no, ln.hs_code, price_minor, s.currency, args.basis,
                                    materials, table)
        got, why = _duty_saved(data_dir, s, result, args.agreement, as_of)
        saved, saved_cur = got if got is not None else (None, None)
        result["duty_saved"], result["duty_saved_currency"], result["duty_saved_why"] = saved, saved_cur, why
        with held(data_dir, s.id):
            out_dir = shipment.folder(data_dir, s.id) / CHECK_DIR
            try:
                html, xlsx = sheets.write(origin_rules.sheet(result, s, langs, as_of), None, out_dir, ln.sku)
            except sheets.SheetError as exc:
                raise _Blocked("E_SHEET_INVALID", str(exc))
            summary = origin_rules.summary(result, as_of, langs[0])
            io_utf8.atomic_write_json(out_dir / (ln.sku + ".json"), summary)
    except (origin_rules.OriginError, shipment.ShipmentError) as exc:
        raise _Blocked(exc.code, str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    if table is not None and any(m.currency != s.currency for m in materials):
        warnings.append(Issue("W_ORIGIN_RATES", "warning", "materials in another currency were converted with the %s rates of %s"
                              % (table.source.upper(), table.rate_date)))
    out = dict(summary)
    out.update({"shipment": s.id, "line": ln.no, "sku": ln.sku, "agreement": args.agreement, "hs": ln.hs_code,
                "basis": args.basis, "price_minor": price_minor, "currency": s.currency, "atoms": result["atoms"],
                "nom_percent": result["nom_percent"], "reason": result["reason"], "rule_status": result["rule_status"],
                "duty_saved": saved, "duty_saved_currency": saved_cur, "duty_saved_why": why, "not_checked": list(origin_rules.NOT_CHECKED),
                "sheet": {"html": str(html), "xlsx": str(xlsx)}, "warnings": _dicts(warnings)})
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("origin", help="the origin check: the bill of materials of a product, and the rule check")
    cmds = group.add_subparsers(dest="origin_command", required=True)
    p = cmds.add_parser("bom", parents=[common], help="save the bill of materials of a product")
    p.add_argument("--sku", required=True, help="the product's SKU")
    p.add_argument("--file", required=True, help="the BOM as JSON: materials with value as text (\"2.10\"), currency, "
                                                 "origin (originating, non_originating or unknown) and optional hs")
    p.set_defaults(func=_cmd_bom)
    p = cmds.add_parser("check", parents=[common], help="check one line against an agreement's rule in the destination pack")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--line", required=True, type=int, help="the line number in the shipment (its SKU has a saved BOM)")
    p.add_argument("--agreement", required=True, help="the agreement id in the destination pack, such as ZZ-FTA")
    p.add_argument("--basis", required=True, choices=("exw", "fob"), help="the price the percent is taken of")
    p.add_argument("--price", required=True, help="the unit price on that basis, a decimal such as 9.05")
    p.add_argument("--rates", help="a saved rate table (JSON) for materials in another currency")
    p.add_argument("--as-of", help="the day of the check, YYYY-MM-DD (default today)")
    p.add_argument("--lang", default="en", help="sheet language, one or two of en, tr, ru (default en)")
    p.set_defaults(func=_cmd_check)
