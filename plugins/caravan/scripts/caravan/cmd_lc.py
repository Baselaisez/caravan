"""The ``lc`` command group: the letter-of-credit record (Task 23a).

Caravan never talks to a bank; it keeps the LC's terms as the user confirmed them, so later checks can use them."""
from __future__ import annotations

import datetime
from dataclasses import asdict
from pathlib import Path

from . import docmodel, io_utf8, lc, packs, profile as profile_mod, receivables, shipment, sheets
from .cliutil import _Blocked, _dicts, _emit, parse_day, parse_langs
from .issues import Issue


def _cmd_record(args) -> int:
    data_dir = Path(args.data)
    try:
        data = io_utf8.read_json(Path(args.file))
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSON errors are ValueErrors
        raise _Blocked("E_INPUT_INVALID", 'the LC file "%s" cannot be read as UTF-8 JSON: %s' % (args.file, exc))
    try:
        record = lc.read_record(data)
        path = lc.save_record(data_dir, args.shipment, record)
    except (lc.LcError, shipment.ShipmentError) as exc:
        raise _Blocked(exc.code, str(exc))
    missing = lc.not_given(record)
    return _emit({"shipment": args.shipment, "file": str(path), "record": record, "not_given": missing,
                  "note": "fields not given: %s; the checks that need them will say not run" % (", ".join(missing) or "none")})


def _read_json(path: str, what: str):
    try:
        return io_utf8.read_json(Path(path))
    except (OSError, ValueError) as exc:
        raise _Blocked("E_INPUT_INVALID", 'the %s file "%s" cannot be read as UTF-8 JSON: %s' % (what, path, exc))


def _load_doc(path: str, what: str):
    try:
        return docmodel.load_doc_input(Path(path))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _Blocked("E_INPUT_INVALID", 'the %s file "%s" cannot be read: %s' % (what, path, exc))


def _cmd_check(args) -> int:
    """The pre-check. It reads the saved LC record, the presentation the user describes, the shipment's linked commercial
    invoice (loaded from ``Invoice.doc_path``, C28) and an optional packing list; it writes the check sheet in workings/ and
    ``lc/last-check.json``. It never talks to a bank."""
    data_dir = Path(args.data)
    as_of = parse_day(args.as_of, "--as-of") if args.as_of else datetime.date.today()
    langs = parse_langs(args.lang)
    warnings = []
    try:
        s = shipment.load(data_dir, args.shipment)
        record = lc.load_record(data_dir, args.shipment)
        if record is None:
            raise _Blocked("E_LC_NO_RECORD", "shipment %s has no LC record yet; save one first with lc record" % args.shipment)
        presentation = lc.read_presentation(_read_json(args.presentation, "presentation"))
        packing = None
        if args.packing:
            packing = _load_doc(args.packing, "packing list")
            if packing.kind != "packing_list":
                raise _Blocked("E_INPUT_INVALID", 'the --packing file "%s" is a %s, not a packing_list' % (args.packing, packing.kind))
        found, issues = receivables.invoices(s)
        warnings.extend(issues)
        errors = [i for i in issues if i.severity == "error"]
        if errors:
            raise _Blocked(errors[0].code, "; ".join(i.message for i in errors))
        invoice = None
        if found:
            invoice = _load_doc(found[0].doc_path, "commercial invoice")
            if len(found) > 1:
                warnings.append(Issue("W_LC_MANY_INVOICES", "warning", "shipment %s has %d commercial invoices; the check uses "
                                      "%s" % (s.id, len(found), found[0].number)))
        profile = None
        if (data_dir / "company.json").is_file():
            try:
                profile = profile_mod.load_profile(data_dir)
            except (OSError, ValueError, TypeError):
                warnings.append(Issue("W_LC_NO_PROFILE", "warning", "the company profile cannot be read, so the beneficiary "
                                      "name is not compared"))
        findings = lc.check(record, presentation, invoice, packing, s, profile)
        try:  # a workings sheet: no brand, and nothing goes to documents/
            html, xlsx = sheets.write(lc.sheet(findings, s, langs, as_of), None, data_dir / "workings",
                                      "lc-check-%s-%s" % (s.id, as_of.isoformat()))
        except sheets.SheetError as exc:
            raise _Blocked("E_SHEET_INVALID", str(exc))
        path = lc.save_last(data_dir, s.id, findings, as_of, langs[0])
    except (lc.LcError, shipment.ShipmentError) as exc:
        raise _Blocked(exc.code, str(exc))
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    out = lc.summary(findings, as_of, langs[0])
    out.update({"shipment": s.id, "not_checked": list(lc.NOT_CHECKED), "findings": [asdict(f) for f in findings],
                "sheet": {"html": str(html), "xlsx": str(xlsx)}, "file": str(path), "warnings": _dicts(warnings)})
    return _emit(out)


def register(sub, common) -> None:
    group = sub.add_parser("lc", help="the letter-of-credit record")
    cmds = group.add_subparsers(dest="lc_command", required=True)
    p = cmds.add_parser("record", parents=[common], help="save the LC's terms, as confirmed by the user")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--file", required=True, help="the LC terms as JSON: canonical decimals and YYYY-MM-DD dates")
    p.set_defaults(func=_cmd_record)
    p = cmds.add_parser("check", parents=[common], help="pre-check the documents you plan to present against the saved LC")
    p.add_argument("--shipment", required=True, help="the shipment id")
    p.add_argument("--presentation", required=True, help="what you present as JSON: presented_on, transport, insurance, "
                                                        "documents_held (canonical decimals and YYYY-MM-DD dates)")
    p.add_argument("--packing", help="the packing list (a packing_list document input), to compare its data with the invoice")
    p.add_argument("--as-of", help="the day of the check, YYYY-MM-DD (default today)")
    p.add_argument("--lang", default="en", help="sheet language, one or two of en, tr, ru (default en)")
    p.set_defaults(func=_cmd_check)
