"""The command line: every command prints one JSON object on stdout.

Exit 0 when OK, 2 when blocked by errors, 1 on a crash."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, List, Optional

from . import checks, docextras, docmodel, history, io_utf8, numbering, packs, products, profile as profile_mod, readback, seller, xlsx
from . import (cmd_buyer, cmd_commit, cmd_contacts, cmd_controls, cmd_contract, cmd_cost, cmd_deal, cmd_draft, cmd_feasibility, cmd_freight, cmd_fx, cmd_hs, cmd_history, cmd_lc, cmd_lists, cmd_load, cmd_market,
               cmd_origin, cmd_pack, cmd_pay, cmd_refund, cmd_report, cmd_requirements, cmd_rfq, cmd_shipment, cmd_tariff)
from .lock import LockTimeout
from .cliutil import _Blocked, _dicts, _emit
from .issues import Issue, errors
from .render_html import render_html
from .render_xlsx import render_xlsx

_DEFAULT_DATA = "./caravan-data"
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HISTORY_KINDS = docmodel.OFFER_KINDS + ("commercial_invoice",)
_UNSAFE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class _Usage(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(message)


def _blocked(*issues: Issue, warnings=()) -> int:
    return _emit({"errors": _dicts(issues), "warnings": _dicts(warnings)}, 2)


# ---------------------------------------------------------------- loading
def _load_profile(data: Path) -> profile_mod.Profile:
    if not (data / "company.json").exists():
        raise _Blocked("E_NO_PROFILE", "no company.json in \"%s\"; set up the company profile first" % data)
    try:
        return profile_mod.load_profile(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise _Blocked("E_PROFILE_INVALID", "company.json cannot be read: %s" % exc)


def _check_date(value: Any, where: str) -> None:
    if not isinstance(value, str) or not _ISO_DATE.match(value):
        raise ValueError("%s must be a date as YYYY-MM-DD, got %r" % (where, value))
    datetime.date.fromisoformat(value)


def _load_doc(path: str):
    """The document and its totals; anything wrong with the input file is E_INPUT_INVALID."""
    try:
        doc = docmodel.load_doc_input(Path(path))
        _check_date(doc.issue_date, "issue_date")
        if doc.legal_invoice is not None:
            _check_date(doc.legal_invoice.date, "legal_invoice.date")
        if doc.validity_days is not None and (isinstance(doc.validity_days, bool) or not isinstance(doc.validity_days, int)):
            raise ValueError("validity_days must be a whole number")
        return doc, docmodel.compute_totals(doc)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be used: %s: %s' % (path, type(exc).__name__, exc))


# ---------------------------------------------------------------- commands
def _cmd_env(args) -> int:
    data = Path(args.data).resolve()
    return _emit({"python": sys.version.split()[0], "data_dir": str(data), "data_dir_exists": data.is_dir()})


def _cmd_profile_check(args) -> int:
    issues = profile_mod.validate_profile(_load_profile(Path(args.data)))
    return _emit({"issues": _dicts(issues)}, 2 if errors(issues) else 0)


def _cmd_import_products(args) -> int:
    try:
        pack = seller.origin_pack(args.data)
    except packs.PackError as exc:
        raise _Blocked("E_PACK_INVALID", str(exc))
    try:
        result = products.import_products(args.file, args.sheet,
                                          number_format=pack.number_format if pack else None,
                                          legacy_encoding=pack.legacy_encoding if pack else None)
    except xlsx.StrictOoxml as exc:
        raise _Blocked("E_XLSX_STRICT", '"%s": %s' % (args.file, exc))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise _Blocked("E_INPUT_INVALID", '"%s" cannot be read: %s' % (args.file, exc))
    except (KeyError, ET.ParseError) as exc:  # a zip that is not an .xlsx (an .ods, say), or a damaged workbook
        raise _Blocked("E_INPUT_INVALID", '"%s" is not a readable Excel workbook (%s: %s); save it as .xlsx or CSV'
                       % (args.file, type(exc).__name__, exc))
    bad = bool(errors(result.issues))
    if not bad:
        products.save_products(Path(args.data), result.products)
    return _emit({"count": 0 if bad else len(result.products), "mapping_used": result.mapping_used,
                  "header_row": result.header_row, "issues": _dicts(result.issues)}, 2 if bad else 0)


def _content_hash(path: str) -> str:
    """SHA-256 of the input document without its languages: a change of language is not a change of content."""
    data = io_utf8.read_json(Path(path))
    data.pop("langs", None)
    text = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _prefix(doc, profile) -> str:
    return profile.quotation_prefix if doc.kind == "quotation" else profile.proforma_prefix


def _shown_number(doc, profile, data: Path, revise: Optional[str], content_hash: str) -> Optional[str]:
    """The number printed on a final document; takes a new one from the counter only for a proforma or a
    quotation, each in its own series."""
    try:
        if revise is not None:
            # Counter.revise knows no prefix: the series is checked here, so a quotation number never goes on a proforma
            if not revise.strip().startswith(_prefix(doc, profile) + "-"):
                raise ValueError("%s is not a %s number, so a %s cannot be revised under it"
                                 % (revise, _prefix(doc, profile), doc.kind))
            return numbering.Counter(data).revise(revise, doc.doc_id, content_hash)
        if doc.kind in docmodel.OFFER_KINDS:
            return numbering.Counter(data).finalize(doc.doc_id, _prefix(doc, profile), int(doc.issue_date[:4]),
                                                    content_hash)
    except numbering.WrongDocument as exc:
        raise _Blocked("E_REVISE_DOC", str(exc))
    except ValueError as exc:
        raise _Blocked("E_NUMBER", str(exc))
    if doc.kind == "commercial_invoice":
        return doc.legal_invoice.number
    if doc.kind == "packing_list":
        return doc.ref
    return None


def _file_name(doc, number: Optional[str]) -> str:
    return _UNSAFE_NAME.sub("_", "%s_%s" % (doc.kind, number or doc.doc_id)).strip()


def _build(args, revise: Optional[str] = None) -> int:
    data = Path(args.data)
    doc, totals = _load_doc(args.input)
    if revise is not None and doc.kind not in docmodel.OFFER_KINDS:
        raise _Blocked("E_REVISE_KIND", "only a proforma or a quotation can be revised, not %s" % doc.kind)
    profile = _load_profile(data)

    preliminary = doc.kind == "packing_list" and (
        not doc.ref or numbering.is_proforma_ref(doc.ref, profile.proforma_prefix, numbering.Counter(data)))
    issues = profile_mod.validate_profile(profile) + checks.check(doc, totals, preliminary, data_dir=data)
    warnings = [i for i in issues if i.severity != "error"]
    if errors(issues):
        return _blocked(*errors(issues), warnings=warnings)
    conv, conv_warnings = docextras.conversion(doc, totals, data)  # before a number is taken: a blocked build uses none
    notes, note_warnings = docextras.origin_notes(doc, profile, data)
    warnings += conv_warnings + note_warnings

    number = _shown_number(doc, profile, data, revise, _content_hash(args.input)) if (args.final or revise is not None) else None

    if profile.logo_path:
        logo = Path(profile.logo_path)
        logo = logo if logo.is_absolute() else data / logo
        if logo.is_file():
            profile = dataclasses.replace(profile, logo_path=str(logo.resolve()))
        else:
            profile = dataclasses.replace(profile, logo_path=None)
            warnings.append(Issue("W_LOGO_MISSING", "warning", "the logo file \"%s\" was not found; no logo is shown" % logo))
    if readback.is_priced(doc.kind):
        for code in doc.langs:
            if readback.words_for(doc, totals, code) is None:
                warnings.append(Issue("W_WORDS_UNAVAILABLE", "warning",
                                      "no amount in words for %s in %s; that line is left out" % (doc.currency, code)))

    if readback.is_priced(doc.kind) and not any(b.currency == doc.currency for b in profile.banks):
        warnings.append(Issue("W_BANK_CURRENCY", "warning", "no bank account in %s is in the profile; %s"
                              % (doc.currency, "the bank block lists the accounts in other currencies"
                                 if profile.banks else "the document shows no bank details")))

    out = (Path(args.out) if args.out else data / "documents").resolve()
    stem = _file_name(doc, number)
    html_path, xlsx_path = out / (stem + ".html"), out / (stem + ".xlsx")
    # Both files are made under temporary names, read back, and only then moved into place: a build that
    # fails, or is blocked, never touches the files an earlier build left (they may be open in Excel).
    out.mkdir(parents=True, exist_ok=True)
    tmp_html, tmp_xlsx = _temp_name(out, stem, ".html"), _temp_name(out, stem, ".xlsx")
    backup = _temp_name(out, stem, ".bak")
    try:
        with open(tmp_html, "w", encoding="utf-8", newline="\n") as f:
            f.write(render_html(doc, totals, profile, number, preliminary, conv, notes))
        render_xlsx(tmp_xlsx, doc, totals, profile, number, preliminary, conv, notes)
        bad = [Issue(i.code, i.severity, "html: " + i.message) for i in readback.compare(
            readback.expected_values(doc, totals, number, conv, notes),
            readback.read_html(tmp_html.read_text(encoding="utf-8")))]
        bad += [Issue(i.code, i.severity, "xlsx: " + i.message) for i in readback.compare(
            readback.expected_xlsx_values(doc, totals, number, conv, notes), readback.read_doc_xlsx(tmp_xlsx))]
        if bad:
            return _blocked(*bad, warnings=warnings)
        _replace_pair(tmp_xlsx, xlsx_path, tmp_html, html_path, backup)
    except _Blocked as exc:
        if getattr(exc, "kept_backup", False):
            backup = None  # the only copy of the earlier workbook: leave it where the message says
        raise
    finally:
        # whatever is left under a temporary name; nothing after a clean move
        _remove(*[p for p in (tmp_html, tmp_xlsx, backup) if p is not None])
    if number is not None and doc.kind in _HISTORY_KINDS:  # a final quotation, proforma or invoice: prices go to the history
        warnings += history.append(data, doc, totals, number, getattr(args, "cost_from", None))
    return _emit({"number": number, "files": [str(html_path), str(xlsx_path)], "warnings": _dicts(warnings),
                  "readback": "ok"})


def _locked(target: Path) -> "_Blocked":
    return _Blocked("E_FILE_LOCKED", "\"%s\" could not be replaced; it may be open in another program "
                    "(for example Excel). Close it and build again." % target.name)


def _replace_pair(tmp_xlsx: Path, xlsx_path: Path, tmp_html: Path, html_path: Path, backup: Path) -> None:
    """Move the new workbook, then the new page, into place. If the page cannot be moved, the earlier workbook
    is put back (or the new one removed when there was none), so a failed build leaves the earlier pair as it was."""
    had_xlsx = xlsx_path.is_file()
    if had_xlsx:
        try:
            shutil.copyfile(str(xlsx_path), str(backup))
        except OSError:
            raise _locked(xlsx_path)
    try:
        os.replace(str(tmp_xlsx), str(xlsx_path))
    except OSError:
        raise _locked(xlsx_path)
    try:
        os.replace(str(tmp_html), str(html_path))
    except OSError:
        try:
            if had_xlsx:
                os.replace(str(backup), str(xlsx_path))
            else:
                xlsx_path.unlink()
        except OSError:
            if had_xlsx:  # the earlier workbook could not be put back: its backup is now the only copy
                err = _Blocked("E_FILE_LOCKED", "\"%s\" could not be replaced and the earlier workbook \"%s\" could not be "
                               "put back; it is kept as \"%s\". Close the files that are open in another program, then "
                               "copy it back." % (html_path.name, xlsx_path.name, backup))
                err.kept_backup = True
                raise err from None
        raise _locked(html_path)


def _temp_name(folder: Path, stem: str, suffix: str) -> Path:
    fd, name = tempfile.mkstemp(dir=str(folder), prefix=".%s." % stem[:40], suffix=suffix + ".tmp")
    os.close(fd)
    return Path(name)


def _remove(*paths: Path) -> None:
    for p in paths:
        try:
            p.unlink()
        except OSError:
            pass


def _cmd_build(args) -> int:
    return _build(args)


def _cmd_revise(args) -> int:
    return _build(args, revise=args.number)


def _cmd_cancel(args) -> int:
    try:
        numbering.Counter(Path(args.data)).cancel(args.number)
    except ValueError as exc:
        raise _Blocked("E_NUMBER", str(exc))
    out = {"number": args.number, "status": "cancelled"}
    warn = history.cancel_number(Path(args.data), args.number)  # its history rows drop out (C18)
    if warn:
        out["warnings"] = _dicts(warn)
    return _emit(out)


def _cmd_match_packing(args) -> int:
    pl, _ = _load_doc(args.packing_list)
    inv, _ = _load_doc(args.invoice)
    issues = readback.match_packing_to_invoice(pl, inv)
    return _emit({"issues": _dicts(issues)}, 2 if errors(issues) else 0)


# ---------------------------------------------------------------- wiring
def _parser() -> argparse.ArgumentParser:
    top = _Parser(prog="caravan_cli.py", description="Caravan engine: prints one JSON object per command.")
    top.add_argument("--data", default=_DEFAULT_DATA, help="data folder (default ./caravan-data)")
    common = _Parser(add_help=False)
    common.add_argument("--data", default=argparse.SUPPRESS, help="data folder (default ./caravan-data)")
    sub = top.add_subparsers(dest="command", required=True)

    sub.add_parser("env", parents=[common], help="Python version and data folder").set_defaults(func=_cmd_env)
    sub.add_parser("profile-check", parents=[common], help="check company.json").set_defaults(func=_cmd_profile_check)
    p = sub.add_parser("import-products", parents=[common], help="import a product list from Excel or CSV")
    p.add_argument("file")
    p.add_argument("--sheet")
    p.set_defaults(func=_cmd_import_products)

    doc = sub.add_parser("doc", help="build, revise, cancel and match documents").add_subparsers(dest="doc_command", required=True)
    p = doc.add_parser("build", parents=[common], help="check, render and read back a document")
    p.add_argument("input")
    p.add_argument("--final", action="store_true", help="issue the number (otherwise a draft)")
    p.add_argument("--cost-from", dest="cost_from", metavar="DOC_ID",
                   help="the quotation whose saved costs give the margin in the price history (default: this document's id)")
    p.add_argument("--out", help="output folder (default <data>/documents)")
    p.set_defaults(func=_cmd_build)
    p = doc.add_parser("revise", parents=[common], help="a new revision of an issued proforma or quotation")
    p.add_argument("number")
    p.add_argument("input")
    p.add_argument("--out", help="output folder (default <data>/documents)")
    p.add_argument("--cost-from", dest="cost_from", metavar="DOC_ID", help="as for `doc build`")
    p.set_defaults(func=_cmd_revise, final=True)
    p = doc.add_parser("cancel", parents=[common], help="cancel an issued number")
    p.add_argument("number")
    p.set_defaults(func=_cmd_cancel)
    p = doc.add_parser("match-packing", parents=[common], help="compare a packing list with its invoice")
    p.add_argument("packing_list")
    p.add_argument("invoice")
    p.set_defaults(func=_cmd_match_packing)
    cmd_pack.register(sub, common)
    cmd_fx.register(sub, common)
    cmd_hs.register(sub, common)
    cmd_cost.register(sub, common)
    cmd_market.register(sub, common)
    cmd_tariff.register(sub, common)
    cmd_lists.register(sub, common)
    cmd_buyer.register(sub, common)
    cmd_report.register(sub, common)
    cmd_feasibility.register(sub, common)
    cmd_contacts.register(sub, common)
    cmd_shipment.register(sub, common)
    cmd_rfq.register(sub, common)
    cmd_freight.register(sub, common)
    cmd_pay.register(sub, common)
    cmd_draft.register(sub, common)
    cmd_lc.register(sub, common)
    cmd_contract.register(sub, common)
    cmd_load.register(sub, common)
    cmd_history.register(sub, common)
    cmd_origin.register(sub, common)
    cmd_requirements.register(sub, common)
    cmd_controls.register(sub, common)
    cmd_refund.register(sub, common)
    cmd_commit.register(sub, common)
    cmd_deal.register(sub, common)
    return top


def main(argv: List[str]) -> int:
    try:
        args = _parser().parse_args(argv)
        return args.func(args)
    except _Usage as exc:
        return _blocked(Issue("E_USAGE", "error", str(exc)))
    except _Blocked as exc:
        return _blocked(exc.issue)
    except LockTimeout as exc:  # it names the file (or the shipment folder) it waited for
        return _blocked(Issue("E_DATA_BUSY", "error", "%s; wait for it to finish and run this again" % exc))
    except Exception as exc:  # a bug, not bad input: say so and keep the traceback on stderr
        traceback.print_exc()
        return _emit({"crash": "%s: %s" % (type(exc).__name__, exc)}, 1)
