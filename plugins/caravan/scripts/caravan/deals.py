"""The deal page and the pipeline (Task 24): one shipment's state in one place, and a list of all of them.

Everything here is read from records the user or an earlier command made: the linked documents, the payment terms and
payments, the status log, and the check summaries (``lc/last-check.json`` and the files later checks write). Nothing is
written except the two sheets, and nothing here shows a margin, a cost or a supplier price: the page is safe to put on a
screen in front of anyone. Every date comparison takes ``as_of``."""
from __future__ import annotations

import dataclasses
from datetime import date
from pathlib import Path
from typing import List, Optional

from . import docmodel, io_utf8, lc, money, numbering, receivables, sheets, statuslog
from . import shipment as shipment_mod
from .issues import Issue
from .labels import label

STAGES = ("quoted", "proforma", "contract", "advance_in", "shipped", "documents_out", "paid", "closed")
NO_STAGE = "none"
CHECK_FILES = ("lc/last-check.json", "origin-check/*.json", "requirements.json", "controls.json")
_SUMMARY = ("result", "as_of", "words")
_UNREADABLE = (shipment_mod.ShipmentError, receivables.ReceivablesError, statuslog.StatusError, lc.LcError, OSError,
               ValueError, KeyError, TypeError)


# ------------------------------------------------------------------ the check summaries (C21)
def read_check(path: Path) -> Optional[dict]:
    """The summary ``{"result", "as_of", "words"}`` a check file holds, or ``None`` when the file is missing, cannot be
    read or lacks one of the three text values. The file may hold more (the findings); only the summary is read here."""
    try:
        data = io_utf8.read_json(Path(path))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) for k in _SUMMARY):
        return None
    return {k: data[k] for k in _SUMMARY}


def _check(path: Path, warnings: List[Issue], shown: str) -> dict:
    if not path.is_file():
        return {"state": "not_run", "result": None, "as_of": None, "words": None}
    found = read_check(path)
    if found is None:
        warnings.append(Issue("W_CHECK_UNREADABLE", "warning", 'the check file "%s" has no readable summary (result, as_of '
                              "and words), so it is shown as unreadable; run the check again" % shown))
        return {"state": "unreadable", "result": None, "as_of": None, "words": None}
    return dict(found, state="run")


# ------------------------------------------------------------------ the records
def _docs(s: shipment_mod.Shipment) -> list:
    out = []
    for path in s.linked_docs:
        try:
            out.append((Path(path), docmodel.load_doc_input(Path(path))))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
            out.append((Path(path), None))
    return out


def _issued(data_dir, doc_id: str) -> Optional[str]:
    """The number a proforma or quotation was issued under, or ``None`` (never issued, cancelled, or no counter file)."""
    try:
        found = numbering.Counter(Path(data_dir)).issued(doc_id)
    except (OSError, ValueError, KeyError):
        return None
    return found[0] if found is not None and found[1] == "issued" else None


def _day(text) -> Optional[date]:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _active(entries) -> list:
    gone = {e.cancels for e in entries if e.event == "cancel"}
    return [e for e in entries if e.event != "cancel" and e.id not in gone]


def _part_due(data_dir, sid: str, payment) -> Optional[str]:
    try:
        terms = receivables.terms_for(data_dir, sid, payment.invoice)
    except receivables.ReceivablesError:
        return None
    return next((t.due for t in terms or () if t.part == payment.part), None)


def stage(data_dir, s: shipment_mod.Shipment, as_of: date, _result: Optional[dict] = None) -> str:
    """The furthest stage reached on ``as_of``, from records only (``NO_STAGE`` when none is): a linked quotation; a linked
    proforma with an issued number; a contract draft in ``contract/``; a payment on a before-shipment part; shipped
    (picked up or departed); documents handed over; every part paid; paid and delivered. A date after ``as_of`` has not
    happened yet,
    except a recorded payment: it counts as ``pay status`` counts it (``page`` warns about one dated after ``as_of``)."""
    reached = set()
    docs = _docs(s)
    if any(d is not None and d.kind == "quotation" for _, d in docs):
        reached.add("quoted")
    if any(d is not None and d.kind == "proforma" and _issued(data_dir, d.doc_id) for _, d in docs):
        reached.add("proforma")
    contract = shipment_mod.folder(data_dir, s.id) / "contract"
    if contract.is_dir() and any(p.is_file() for p in contract.iterdir()):
        reached.add("contract")
    paid_in = receivables.active_payments(receivables.payments(data_dir, s.id))
    if any(p.amount_minor > 0 and _part_due(data_dir, s.id, p) == "before_shipment" for p in paid_in):
        reached.add("advance_in")
    entries = statuslog.load(data_dir, s.id)
    shipped = receivables.shipped_on(entries)
    if shipped is not None and shipped <= as_of:
        reached.add("shipped")
    docs_day = _day(receivables.documents_date(data_dir, s.id))
    if docs_day is not None and docs_day <= as_of:
        reached.add("documents_out")
    result = _result if _result is not None else receivables.status(data_dir, s, as_of, None, None)
    if result["parts"] and all(r["open_minor"] == 0 for r in result["parts"]):
        reached.add("paid")
        if any(e.event == "delivered" and e.on <= as_of.isoformat() for e in _active(entries)):
            reached.add("closed")
    return max(reached, key=STAGES.index) if reached else NO_STAGE


# ------------------------------------------------------------------ the page
def _document_rows(data_dir, docs) -> List[dict]:
    rows = []
    for path, doc in docs:
        if doc is None:
            rows.append({"kind": None, "file": path.name, "number": None, "doc_id": None})
            continue
        number = doc.legal_invoice.number if doc.legal_invoice is not None else _issued(data_dir, doc.doc_id)
        rows.append({"kind": doc.kind, "file": path.name, "number": number, "doc_id": doc.doc_id})
    return rows


def page(data_dir, s: shipment_mod.Shipment, as_of: date) -> dict:
    """One shipment's state on ``as_of`` (strings, integers and lists only; no margin, cost or supplier price).

    ``totals`` is per currency: amount, received and open in the smallest unit. ``next_due`` is the earliest due date of
    a part that is still open (``None`` when none is known). Each of ``lc``, ``requirements`` and ``controls`` (and each
    file in ``origin``) is ``{"state": "not_run" | "unreadable" | "run", "result", "as_of", "words"}``. ``next_steps``
    are codes (``terms``, ``lc_check``, ``status``, ``warnings``) for what is missing."""
    result = receivables.status(data_dir, s, as_of, None, None)
    warnings: List[Issue] = [i for i in result["issues"] if i.code != "W_HOME_CURRENCY_UNKNOWN"]
    entries = statuslog.load(data_dir, s.id)
    view = statuslog.view(entries, s.promised_date, as_of)
    warnings += view["issues"]
    try:
        award = shipment_mod.load_award(data_dir, s.id)
    except shipment_mod.ShipmentError as exc:
        award = None
        warnings.append(Issue("W_AWARD_UNREADABLE", "warning", "an award file cannot be read; see the shipment"))
    if shipment_mod.stale_issues(s, award, data_dir):  # a fixed sentence: the detail names suppliers and amounts
        warnings.append(Issue("W_AWARD_STALE", "warning", "a supplier or freight award is out of date; see the shipment"))
    for p in receivables.active_payments(receivables.payments(data_dir, s.id)):
        if p.on > as_of.isoformat():
            warnings.append(Issue("W_PAYMENT_AFTER_AS_OF", "warning", "payment %d is dated %s, after %s; it is counted, as "
                                  "pay status counts it" % (p.id, p.on, as_of.isoformat())))
    folder = shipment_mod.folder(data_dir, s.id)
    checks = {"lc": _check(folder / "lc" / lc.LAST_CHECK_FILE, warnings, "lc/last-check.json"),
              "requirements": _check(folder / "requirements.json", warnings, "requirements.json"),
              "controls": _check(folder / "controls.json", warnings, "controls.json")}
    origin = []
    for path in sorted((folder / "origin-check").glob("*.json")) if (folder / "origin-check").is_dir() else []:
        origin.append(dict(_check(path, warnings, "origin-check/" + path.name), file=path.name))
    latest = view["latest"]
    totals = [{"currency": c, "amount_minor": t["amount_minor"], "received_minor": t["received_minor"],
               "open_minor": t["open_minor"]} for c, t in sorted(result["totals"].items())]
    dues = [r["due_date"] for r in result["parts"] if r["open_minor"] > 0 and r["due_date"]]
    steps = []
    if not result["parts"] and receivables.terms_for(data_dir, s.id, None) is None:
        steps.append("terms")
    if (folder / "lc" / lc.RECORD_FILE).is_file() and checks["lc"]["state"] == "not_run":
        steps.append("lc_check")
    if not _active(entries):
        steps.append("status")
    if warnings:
        steps.append("warnings")
    return {"shipment": s.id, "as_of": as_of.isoformat(), "buyer": None if s.buyer is None else s.buyer.name,
            "destination": s.destination, "rule": s.rule, "named_place": s.named_place, "currency": s.currency,
            "stage": stage(data_dir, s, as_of, result), "documents": _document_rows(data_dir, _docs(s)),
            "totals": totals, "next_due": min(dues) if dues else None, "lc": checks["lc"], "origin": origin,
            "requirements": checks["requirements"], "controls": checks["controls"],
            "latest_event": None if latest is None else {"event": latest.event, "on": latest.on, "place": latest.place,
                                                         "days_since": view["days_since"]},
            "warnings": [dataclasses.asdict(i) for i in warnings], "next_steps": steps}


# ------------------------------------------------------------------ the sheets
def _amounts(page_: dict, key: str, lang: str) -> Optional[str]:
    return "; ".join("%s %s" % (money.format_minor(t[key], t["currency"], lang), t["currency"]) for t in page_["totals"]) or None


def _check_text(c: dict, lang: str) -> str:
    if c["state"] == "not_run":
        return label("ds_not_run", lang)
    if c["state"] == "unreadable":
        return label("ds_unreadable", lang)
    return "%s (%s)" % (c["words"], c["as_of"])


def _event_text(e: Optional[dict]) -> Optional[str]:
    return None if e is None else " ".join(x for x in (e["event"], e["on"], e["place"]) if x)


def page_sheet(page_: dict, langs) -> sheets.Sheet:
    """``<data>/desk/deal_<id>``: a workings sheet (no brand, no margin). Strings only; read back by ``sheets.write``."""
    langs = list(langs)
    lang = langs[0]
    origin = "; ".join("%s: %s" % (c["file"], _check_text(c, lang)) for c in page_["origin"]) or label("ds_not_run", lang)
    stage_ = page_["stage"]
    fields = [sheets.Field("shipment", "cmp_shipment", page_["shipment"]), sheets.Field("as_of", "cmp_as_of", page_["as_of"]),
              sheets.Field("buyer", "ds_buyer", page_["buyer"]), sheets.Field("destination", "ds_destination", page_["destination"]),
              sheets.Field("rule", "ds_rule", page_["rule"]), sheets.Field("place", "ds_place", page_["named_place"]),
              sheets.Field("currency", "ds_currency", page_["currency"]),
              sheets.Field("stage", "ds_stage", label("ds_stage_" + stage_, lang)),
              sheets.Field("total", "ds_invoice_total", _amounts(page_, "amount_minor", lang)),
              sheets.Field("received", "ds_received", _amounts(page_, "received_minor", lang)),
              sheets.Field("open", "ds_open", _amounts(page_, "open_minor", lang)),
              sheets.Field("next_due", "ds_next_due", page_["next_due"]),
              sheets.Field("latest", "ds_latest_event", _event_text(page_["latest_event"])),
              sheets.Field("lc", "ds_lc", _check_text(page_["lc"], lang)), sheets.Field("origin", "ds_origin", origin),
              sheets.Field("requirements", "ds_requirements", _check_text(page_["requirements"], lang)),
              sheets.Field("controls", "ds_controls", _check_text(page_["controls"], lang))]
    tables = []
    if page_["documents"]:
        rows = [{"kind": label("ds_kind_" + (d["kind"] or "unreadable"), lang), "file": d["file"], "number": d["number"]}
                for d in page_["documents"]]
        tables.append(sheets.Table("documents", "ds_documents", [sheets.Column(k, "ds_c_" + k) for k in ("kind", "file", "number")], rows))
    if page_["next_steps"]:
        tables.append(sheets.Table("steps", "ds_next_steps", [sheets.Column("step", "ds_c_step")],
                                   [{"step": label("ds_next_" + k, lang)} for k in page_["next_steps"]]))
    return sheets.Sheet(kind="deal", title="ds_title_page", langs=langs, issue_date=page_["as_of"], number=None, banner=None,
                        fields=fields, tables=tables, notes=[w["message"] for w in page_["warnings"]])


# ------------------------------------------------------------------ the pipeline
def pipeline(data_dir, as_of: date) -> List[dict]:
    """One row per shipment, sorted by next due date (``None`` last), then id. A shipment that cannot be read is a row with a
    ``W_SHIPMENT_UNREADABLE`` warning, not a crash."""
    root = Path(data_dir) / "shipments"
    rows = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        if not (folder / shipment_mod.FILE_NAME).is_file():
            continue
        try:
            p = page(data_dir, shipment_mod.load(data_dir, folder.name), as_of)
        except _UNREADABLE as exc:
            rows.append({"id": folder.name, "buyer": None, "destination": None, "stage": None, "totals": [], "next_due": None,
                         "latest_event": None, "warnings": [{"code": "W_SHIPMENT_UNREADABLE", "severity": "warning",
                                                             "message": "shipment %s cannot be read: %s" % (folder.name, exc),
                                                             "line": None}]})
            continue
        rows.append({"id": p["shipment"], "buyer": p["buyer"], "destination": p["destination"], "stage": p["stage"],
                     "totals": p["totals"], "next_due": p["next_due"], "latest_event": p["latest_event"],
                     "warnings": p["warnings"]})
    return sorted(rows, key=lambda r: (r["next_due"] is None, r["next_due"] or "", r["id"]))


def pipeline_sheet(rows: List[dict], langs, as_of: date) -> sheets.Sheet:
    """``<data>/desk/pipeline``: a workings sheet, one line per shipment."""
    langs = list(langs)
    lang = langs[0]
    out = []
    for r in rows:
        open_ = "; ".join("%s %s" % (money.format_minor(t["open_minor"], t["currency"], lang), t["currency"])
                          for t in r["totals"]) or None
        out.append({"id": r["id"], "buyer": r["buyer"], "destination": r["destination"],
                    "stage": None if r["stage"] is None else label("ds_stage_" + r["stage"], lang), "open": open_,
                    "next_due": r["next_due"], "latest": _event_text(r["latest_event"]),
                    "warnings": str(len(r["warnings"])) if r["warnings"] else None})
    cols = [sheets.Column(k, "ds_c_" + k) for k in ("id", "buyer", "destination", "stage", "open", "next_due", "latest", "warnings")]
    return sheets.Sheet(kind="pipeline", title="ds_title_pipeline", langs=langs, issue_date=as_of.isoformat(), number=None,
                        banner=None, fields=[sheets.Field("as_of", "cmp_as_of", as_of.isoformat())],
                        tables=[sheets.Table("rows", "ds_pipeline_rows", cols, out)] if out else [], notes=[])
