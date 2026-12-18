"""Price and margin history: what each final quotation, proforma or invoice sold for, and the margin where the cost
is known (Task 27).

Rows are internal: ``<data>/workings/history.jsonl``, never under ``documents/``. The log is append-only: a row is
never changed or removed, and a wrong one is corrected by a cancelling entry (``cancels: <id>``), as in
``statuslog``. A row whose (number, sku) is already in the file is skipped, so building the same final document
again never adds twice; a revision (the same doc id under a new number) cancels the old number's rows (C18).

Money is integer minor units. The margin is ``pricing._margin(line_total, qty x unit cost)``: on the price,
2 decimals, rounded once, half-up. A missing cost is ``null`` and the margin with it, never 0."""
from __future__ import annotations

import json
import os
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional

from . import incoterms, io_utf8, landed, money, pricing, textfold
from .issues import Issue
from .lock import FileLock, LockTimeout

HISTORY_FILE = "history.jsonl"
_UNSAFE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _workings(data_dir) -> Path:
    return Path(data_dir) / "workings"


def history_file(data_dir) -> Path:
    return _workings(data_dir) / HISTORY_FILE


def costs_file(data_dir, doc_id: str) -> Path:
    """``<data>/workings/costs_<doc_id>.json``, written by ``cost quote``: {currency, lines: {sku: {qty, cost_minor}}}
    where ``cost_minor`` is the cost of one unit."""
    return _workings(data_dir) / ("costs_%s.json" % _UNSAFE_NAME.sub("_", doc_id).strip())


def write_costs(data_dir, doc_id: str, currency: str, lines: Dict[str, dict]) -> Path:
    path = costs_file(data_dir, doc_id)
    io_utf8.atomic_write_json(path, {"currency": currency, "lines": lines})
    return path


def unit_costs(q: dict, landed_result: Optional[dict] = None) -> Dict[str, dict]:
    """The cost of each SKU of a `pricing.quote` result: ``cost_minor`` of one unit (for display) and the exact
    ``line_cost_minor`` (from the quote's own unrounded cost), which the margin is worked from so it is rounded once.
    Freight and insurance shown apart are not in the goods cost. A line with no SKU or quantity has none."""
    apart = [part for part, _ in pricing._APART if q.get("separate_costs") and incoterms.includes(q["rule"], part)]
    out = {}
    for i, ln in enumerate(q["lines"]):
        qty = Fraction(str(ln["qty"]))
        if ln.get("sku") and qty > 0 and ln["cost"] is not None:
            cost = ln["cost"] - (sum(landed_result["lines"][i][p] for p in apart) if landed_result and apart else 0)
            out[ln["sku"]] = {"qty": str(ln["qty"]), "cost_minor": landed._half_up(Fraction(cost) / qty),
                              "line_cost_minor": cost}
    return out


def _read_rows(path: Path):
    """(rows, number of lines skipped): a line that is not JSON or not a row is skipped, never a crash."""
    rows, bad = _read_rows_lines(path)
    return rows, len(bad)


def _read_rows_lines(path: Path):
    """(rows, the numbers of the lines skipped, from 1). A UTF-8 byte order mark an editor left at the start is read."""
    rows, bad = [], []
    if not path.is_file():
        return rows, bad
    for n, text in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        if not text.strip():
            continue
        try:
            r = json.loads(text)
            ok = (isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("id", "date", "number", "sku", "doc_id",
                                                                                "currency", "qty"))
                  and _whole(r.get("line_total")) and _whole(r.get("unit_price"))
                  and all(r.get(k) is None or _whole(r.get(k)) for k in ("cost_minor", "line_cost_minor"))
                  and (r.get("cancels") is None or isinstance(r.get("cancels"), str)))
            if ok:
                Fraction(r["qty"])
                money.exponent(r["currency"])
        except (ValueError, TypeError, KeyError, ZeroDivisionError):
            ok = False
        if ok:
            r.setdefault("buyer", None)
            r.setdefault("cost_minor", None)
            r.setdefault("line_cost_minor", None)
            r.setdefault("rule", None)
            r.setdefault("cancels", None)
            rows.append(r)
        else:
            bad.append(n)
    return rows, bad


def _whole(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _active(rows: List[dict]) -> List[dict]:
    """The rows no cancelling entry points at (the cancelling entries themselves are not rows of the history)."""
    gone = {r["cancels"] for r in rows if r.get("cancels")}
    return [r for r in rows if not r.get("cancels") and r["id"] not in gone]


def _key(row: dict):
    return row["number"], row["sku"]


def _bad_costs(why: str, doc_id: str) -> List[Issue]:
    return [Issue("W_HISTORY_COST_INVALID", "warning", "the saved costs of %r are not usable (%s), so the history was "
                  "written without cost and margin" % (doc_id, why))]


def _read_costs(data_dir, doc_id: str, currency: str, explicit: bool):
    """(sku -> {unit, line, qty}, issues) from ``costs_<doc_id>.json``. Never raises: a file or an entry that is
    missing, in another currency, or has a float, negative or boolean amount gives nothing known and a warning."""
    path = costs_file(data_dir, doc_id)
    if not path.is_file():
        if explicit:
            return {}, [Issue("W_HISTORY_COST_MISSING", "warning", "no costs were saved for %r, so the cost and margin "
                              "in the history are not known" % doc_id)]
        return {}, []
    try:
        data = io_utf8.read_json(path)
        if not isinstance(data, dict) or not isinstance(data.get("lines"), dict) or not isinstance(data.get("currency"), str):
            return {}, _bad_costs("not the expected shape", doc_id)
    except (OSError, ValueError):
        return {}, _bad_costs("the file cannot be read", doc_id)
    if data["currency"] != currency:
        return {}, [Issue("W_HISTORY_COST_CURRENCY", "warning", "the costs of %r are in %s but the document is in %s; "
                          "the cost and margin in the history are not known" % (doc_id, data["currency"], currency))]
    out, issues = {}, []
    for sku, v in data["lines"].items():
        try:
            unit, line = v["cost_minor"], v.get("line_cost_minor")
            if not (_whole(unit) and unit >= 0 and (line is None or (_whole(line) and line >= 0))):
                raise ValueError(sku)
            qty = Fraction(str(v["qty"])) if line is not None else None
            if qty is not None and qty <= 0:
                raise ValueError(sku)
            out[sku] = {"unit": unit, "line": line, "qty": qty}
        except (ValueError, KeyError, TypeError, AttributeError, ZeroDivisionError):
            issues += _bad_costs("the entry for %r has a missing, fractional, negative or non-numeric amount" % sku, doc_id)
    return out, issues


def _line_cost(cost: dict, qty: Fraction) -> int:
    """The cost of ``qty`` units, rounded once: the quote's exact line cost scaled to this quantity, or (an older
    file) the unit cost times the quantity."""
    if cost["line"] is not None:
        return landed._half_up(Fraction(cost["line"]) * qty / cost["qty"])
    return landed._half_up(qty * cost["unit"])


def _unit_minor(unit_price: Decimal, currency: str) -> int:
    return landed._half_up(Fraction(unit_price) * 10 ** money.exponent(currency))


def _cancels(rows: List[dict], serial: int, pick) -> List[dict]:
    out = []
    for old in _active(rows):
        if pick(old):
            serial += 1
            out.append(dict(old, id="H%04d" % serial, cancels=old["id"]))
    return out


def _write(path: Path, new: List[dict]) -> None:
    if new:
        text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in new)
        with open(str(path), "ab") as f:  # appended, never rewritten
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())


def append(data_dir, doc, totals, number: str, cost_from: Optional[str]) -> List[Issue]:
    """One row per line of a final document. Skips a (number, sku) already in the file; cancels the rows of an
    earlier number of the same doc id (a revision). A failure, whatever it is, warns (``W_HISTORY_NOT_WRITTEN``) and
    never blocks or crashes the document."""
    if not number:
        return []
    try:
        costs, issues = _read_costs(data_dir, cost_from or doc.doc_id, doc.currency, cost_from is not None)
        path = history_file(data_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(path):
            rows, _ = _read_rows(path)
            lines = sum(1 for t in path.read_text(encoding="utf-8", errors="replace").splitlines() if t.strip()) \
                if path.is_file() else 0
            seen = {_key(r) for r in rows if not r.get("cancels")}
            new = _cancels(rows, lines, lambda o: o["doc_id"] == doc.doc_id and o["number"] != number)
            serial = lines + len(new)
            for ln, total in zip(doc.lines, totals.line_minor):
                sku = ln.sku or "line-%d" % ln.no
                if (number, sku) in seen:
                    continue
                serial += 1
                c = costs.get(sku)
                new.append({"id": "H%04d" % serial, "date": doc.issue_date, "buyer": doc.buyer.name if doc.buyer else None,
                            "sku": sku, "qty": str(ln.qty), "unit_price": _unit_minor(ln.unit_price, doc.currency),
                            "line_total": total, "currency": doc.currency, "rule": doc.incoterm, "number": number,
                            "doc_id": doc.doc_id, "cost_minor": None if c is None else c["unit"],
                            "line_cost_minor": None if c is None else _line_cost(c, Fraction(str(ln.qty))),
                            "cancels": None})
            _write(path, new)
    except Exception as exc:  # the document is already built: the history must never take it down
        return [Issue("W_HISTORY_NOT_WRITTEN", "warning", "the price history was not updated (%s); the document is "
                      "not affected" % exc)]
    return issues


def cancel_number(data_dir, number: str) -> List[Issue]:
    """A cancelled document's rows drop out of the history: one cancelling entry for each of the number's rows (C18)."""
    try:
        path = history_file(data_dir)
        if not path.is_file():
            return []
        with FileLock(path):
            rows, _ = _read_rows(path)
            lines = sum(1 for t in path.read_text(encoding="utf-8", errors="replace").splitlines() if t.strip())
            _write(path, _cancels(rows, lines, lambda o: o["number"] == number))
    except Exception as exc:
        return [Issue("W_HISTORY_NOT_WRITTEN", "warning", "the price history was not updated (%s)" % exc)]
    return []


def _major(minor: Optional[int], currency: str) -> Optional[str]:
    if minor is None:
        return None
    return format(Decimal(minor).scaleb(-money.exponent(currency)), "f")


def _margin(row: dict) -> Optional[str]:
    """The margin on the price, or None when the cost is not known (never 0). Worked once from the exact line cost
    (an older row: the unit cost times the quantity)."""
    if row["cost_minor"] is None:
        return None
    cost = row["line_cost_minor"]
    if cost is None:
        cost = landed._half_up(Fraction(row["qty"]) * row["cost_minor"])
    return pricing._margin(row["line_total"], cost)


def _entry(row: dict) -> dict:
    cur = row["currency"]
    return {"date": row["date"], "buyer": row["buyer"], "number": row["number"], "doc_id": row["doc_id"],
            "sku": row["sku"], "qty": row["qty"], "rule": row["rule"], "currency": cur,
            "unit_price": _major(row["unit_price"], cur), "unit_cost": _major(row["cost_minor"], cur),
            "margin_pct": _margin(row), "change_points": None}


def _with_changes(entries: List[dict]) -> List[dict]:
    """Date order, and each margin's change in points from the one before it (same currency, both known)."""
    entries = sorted(entries, key=lambda e: e["date"])
    last = None
    for e in entries:
        if e["margin_pct"] is not None:
            if last is not None and last["currency"] == e["currency"]:
                e["change_points"] = format(Decimal(e["margin_pct"]) - Decimal(last["margin_pct"]), "f")
            last = e
    return entries


def show(data_dir, buyer: Optional[str], sku: Optional[str]) -> dict:
    """Per buyer and SKU, and per SKU across buyers: price, unit cost, margin % and its change in points.
    ``W_PRICE_BELOW_COST`` for a price under the unit cost."""
    rows, bad = _read_rows(history_file(data_dir))
    rows = _active(rows)
    if buyer is not None:
        rows = [r for r in rows if r["buyer"] is not None and textfold.fold(r["buyer"]) == textfold.fold(buyer)]
    if sku is not None:
        rows = [r for r in rows if textfold.fold(r["sku"]) == textfold.fold(sku)]
    grouped: Dict[tuple, List[dict]] = {}
    by_sku: Dict[str, List[dict]] = {}
    for r in rows:
        e = _entry(r)
        grouped.setdefault((r["buyer"], r["sku"], r["currency"]), []).append(e)
        by_sku.setdefault(r["sku"], []).append(dict(e))
    series = [{"buyer": b, "sku": s, "currency": c, "entries": _with_changes(es)}
              for (b, s, c), es in sorted(grouped.items(), key=lambda kv: (str(kv[0][0]), kv[0][1], kv[0][2]))]
    across = {s: _with_changes(es) for s, es in sorted(by_sku.items())}
    warnings = []
    if bad:
        warnings.append(Issue("W_HISTORY_LINE_SKIPPED", "warning", "%d line%s of the history file could not be read and %s "
                              "left out" % (bad, "" if bad == 1 else "s", "was" if bad == 1 else "were")))
    for r in rows:
        if r["cost_minor"] is not None and _margin(r) is not None and Decimal(_margin(r)) < 0:
            warnings.append(Issue("W_PRICE_BELOW_COST", "warning", "%s on %s was priced at %s %s, below its unit cost of "
                                  "%s" % (r["sku"], r["number"], _major(r["unit_price"], r["currency"]), r["currency"],
                                          _major(r["cost_minor"], r["currency"]))))
    return {"series": series, "by_sku": across, "warnings": warnings, "rows": len(rows)}
