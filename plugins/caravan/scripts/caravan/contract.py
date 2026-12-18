"""The sales-contract draft: plain headings and Caravan's short text over the figures of a final proforma.

It is a draft for a lawyer, never a contract Caravan vouches for. It holds no model-contract text and no Incoterms text
(only the rule's code and the named place). The CISG line follows both country packs (owner decision Q3); the governing
law and the court are never filled in by Caravan: they stay blank unless the user gives them in their own words."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import List, Optional, Tuple

from . import docmodel, money, numbering, sheets
from .docmodel import DocInput, Totals
from .issues import Issue
from .labels import bilingual, label
from .packs import TO_CONFIRM_MARK, Pack, confirm_issue
from .profile import Profile
from .receivables import TermPart
from .render_html import dmy
from .shipment import Shipment


class ContractError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def cisg_line(origin: Optional[Pack], destination: Optional[Pack], excluded: bool) -> Tuple[str, List[Issue]]:
    """A labels.json key when the CISG is settled, else ``[TO CONFIRM]`` with ``W_PACK_TO_CONFIRM``. Both packs recording a
    contracting state (and neither marking the entry to confirm) names the CISG as applying; one flag excludes it."""
    if excluded:
        return "cisg_excluded", []
    packs_ = (("origin", origin), ("destination", destination))
    if all(p is not None and p.cisg is True and not p.cisg_to_confirm for _, p in packs_):
        return "cisg_applies", []
    issues: List[Issue] = []
    for role, pack in packs_:
        if pack is None:
            issues.append(Issue("W_PACK_TO_CONFIRM", "warning", "%s there is no %s country pack, so whether the CISG "
                                "applies is not known: confirm it with your lawyer" % (TO_CONFIRM_MARK, role)))
        elif pack.cisg_to_confirm or pack.cisg is None:
            issues.append(confirm_issue(pack, "cisg"))
        elif pack.cisg is False:
            issues.append(Issue("W_PACK_TO_CONFIRM", "warning", "%s the %s pack records %s as not a CISG contracting "
                                "state: confirm with your lawyer how the CISG stands for this contract"
                                % (TO_CONFIRM_MARK, role, pack.country)))
    return TO_CONFIRM_MARK, issues


def final_number(data_dir, doc: DocInput, content_hash: Optional[str] = None) -> str:
    """The number issued for this proforma, with " Rev. n" for a revised one. The proforma must be the content that number
    was issued for (its latest revision): ``E_CONTRACT_NOT_FINAL`` (no number), ``E_CONTRACT_CANCELLED`` or
    ``E_CONTRACT_CHANGED`` (edited after it was issued)."""
    if doc.kind != "proforma":
        raise ContractError("E_CONTRACT_MISMATCH", "the contract is made from a proforma, not a %s" % doc.kind)
    found = numbering.Counter(Path(data_dir)).issued(doc.doc_id)
    if found is None:
        raise ContractError("E_CONTRACT_NOT_FINAL", "the proforma %s has no issued number: build it with doc build --final "
                            "first, then make the contract" % doc.doc_id)
    number, status, issued_hash = found
    if status == "cancelled":
        raise ContractError("E_CONTRACT_CANCELLED", "%s was cancelled, so no contract is made from it: issue a new proforma "
                            "with doc build --final under a new doc_id" % number)
    if content_hash is not None and issued_hash is not None and content_hash != issued_hash:
        raise ContractError("E_CONTRACT_CHANGED", "this proforma file differs from the content %s was issued for: restore "
                            "it, or issue the change with doc revise, and link that final proforma" % number)
    return number


def _figures(doc: DocInput):
    totals = docmodel.compute_totals(doc)
    rows = [(ln.description, ln.hs_code, ln.qty, ln.unit, ln.unit_price) for ln in doc.lines]
    return doc.currency, rows, totals.line_minor, totals.total_minor


def check_matches(doc: DocInput, s: Shipment) -> None:
    """The lines and the total equal the shipment's linked proforma to the minor unit, else ``E_CONTRACT_MISMATCH``."""
    mine = _figures(doc)
    linked = []
    for path in s.linked_docs:
        try:
            other = docmodel.load_doc_input(Path(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
            continue
        if other.kind == "proforma":
            linked.append(other)
    if not linked:
        raise ContractError("E_CONTRACT_MISMATCH", "shipment %s has no linked proforma: link the final proforma with "
                            "shipment link first" % s.id)
    if not any(_figures(o) == mine for o in linked):
        raise ContractError("E_CONTRACT_MISMATCH", "the lines or the total of this proforma differ from the proforma linked "
                            "to shipment %s; make the contract from the same final proforma" % s.id)


def _each(langs: List[str], make) -> str:
    return " / ".join(make(lang) for lang in langs)


def _party(name: str, address_lines, country: str) -> str:
    return ", ".join([name] + list(address_lines) + [country])


def _due(due: str, lang: str) -> str:
    if due in ("before_shipment", "against_documents"):
        return label("ct_due_" + due, lang)
    if "_days_after_" in due:
        n, _, base = due.partition("_days_after_")
        return label("ct_due_days_after_" + base, lang).format(n=n)
    return label("ct_due_on", lang).format(date=dmy(due))


def _payment(terms: Optional[List[TermPart]], doc: DocInput, langs: List[str]) -> Optional[str]:
    if terms:
        def make(lang: str) -> str:
            return "; ".join(label("ct_pay_part", lang).format(percent=format(p.percent.normalize(), "f"),
                                                               due=_due(p.due, lang)) for p in terms)
        return _each(langs, make)
    return doc.payment_terms or None


def _number(value: Decimal) -> str:
    return format(value, "f")


def contract_sheet(doc: DocInput, totals: Totals, profile: Profile, s: Shipment, terms: Optional[List[TermPart]],
                   langs: List[str], origin: Optional[Pack], destination: Optional[Pack], exclude_cisg: bool,
                   law: Optional[str], disputes: Optional[str], issue_date: date,
                   number: Optional[str] = None) -> Tuple[sheets.Sheet, List[Issue]]:
    """The draft as a sheet (it goes through ``sheets.write``, which reads both files back). Returns the sheet and the
    warnings: ``W_CONTRACT_BLANK`` for what only the user can give, ``W_PACK_TO_CONFIRM`` for the CISG."""
    first = langs[0]
    cur = doc.currency

    def amount(minor: int) -> str:
        return "%s %s" % (money.format_minor(minor, cur, first), cur)

    rows = []
    for ln, minor in zip(doc.lines, totals.line_minor):
        rows.append({"no": str(ln.no), "description": ln.description, "hs_code": ln.hs_code, "qty": _number(ln.qty),
                     "unit": ln.unit, "unit_price": _number(ln.unit_price), "amount": money.format_minor(minor, cur, first)})
    goods = sheets.Table("goods", "ct_goods", [
        sheets.Column("no", "no"), sheets.Column("description", "description"), sheets.Column("hs_code", "hs_code"),
        sheets.Column("qty", "qty"), sheets.Column("unit", "unit"), sheets.Column("unit_price", "unit_price"),
        sheets.Column("amount", "amount")], rows)

    buyer = doc.buyer or s.buyer
    seller_name = profile.name
    buyer_text = TO_CONFIRM_MARK if buyer is None else _party(buyer.name, buyer.address_lines, buyer.country)
    delivery = doc.lead_time or (dmy(s.promised_date) if s.promised_date else None)
    payment = _payment(terms, doc, langs)
    cisg_key, issues = cisg_line(origin, destination, exclude_cisg)
    cisg_text = TO_CONFIRM_MARK if cisg_key == TO_CONFIRM_MARK else bilingual("ct_" + cisg_key, langs)
    packing = _each(langs, lambda lang: label("ct_packing_text", lang).format(
        boxes=totals.boxes, gross=_number(totals.gross_kg)))
    law = law.strip() if law and law.strip() else None
    disputes = disputes.strip() if disputes and disputes.strip() else None
    by_user = bilingual("ct_entered_by_user", langs)
    law_shown = None if law is None else "%s (%s)" % (law, by_user)
    disputes_shown = None if disputes is None else "%s (%s)" % (disputes, by_user)
    signatures = "\n".join("%s: %s ______________" % (_each(langs, lambda lang, k=key: label(k, lang)), who)
                           for key, who in (("ct_seller", seller_name),
                                            ("ct_buyer", TO_CONFIRM_MARK if buyer is None else buyer.name)))

    fields = [
        sheets.Field("seller", "ct_seller", _party(seller_name, profile.address_lines, profile.country)),
        sheets.Field("buyer", "ct_buyer", buyer_text),
        sheets.Field("goods", "goods", amount(totals.goods_minor)),
        sheets.Field("freight", "freight", amount(totals.freight_minor)),
        sheets.Field("insurance", "insurance", amount(totals.insurance_minor)),
        sheets.Field("total", "total", amount(totals.total_minor)),
        sheets.Field("rule", "ct_rule", "%s %s, Incoterms® 2020" % (doc.incoterm, doc.named_place)),
        sheets.Field("delivery", "ct_delivery", delivery),
        sheets.Field("packing", "ct_packing", packing),
        sheets.Field("payment", "ct_payment", payment),
        sheets.Field("documents", "ct_documents", bilingual("ct_documents_text", langs)),
        sheets.Field("inspection", "ct_inspection", bilingual("ct_inspection_text", langs)),
        sheets.Field("risk", "ct_risk", bilingual("ct_risk_text", langs)),
        sheets.Field("cisg", "ct_cisg", cisg_text),
        sheets.Field("law", "ct_law", law_shown),
        sheets.Field("disputes", "ct_disputes", disputes_shown),
        sheets.Field("language", "ct_language", _each(langs, lambda lang: label("ct_language_text", lang).format(
            langs=", ".join(x.upper() for x in langs)))),
        sheets.Field("signatures", "ct_signatures", signatures)]

    blank = [name for name, value in (("governing law", law), ("disputes", disputes)) if value is None]
    if blank:
        issues.append(Issue("W_CONTRACT_BLANK", "warning", "left blank for you: %s. Caravan does not propose a law, a court "
                            "or an arbitration body: choose them with your lawyer, then give them with --law and "
                            "--disputes in your own words" % ", ".join(blank)))
    open_terms = [name for name, value in (("delivery period", delivery), ("payment terms", payment)) if value is None]
    if open_terms:
        issues.append(Issue("W_CONTRACT_TERM_MISSING", "warning", "not on record yet, so blank: %s (set the payment terms "
                            "with pay terms --shipment, the delivery period in the proforma's lead time)"
                            % ", ".join(open_terms)))
    notes = [bilingual("ct_note_draft", langs), bilingual("ct_note_lawyer", langs)]
    sheet = sheets.Sheet(kind="contract", title="ct_title", langs=list(langs), issue_date=issue_date.isoformat(),
                         number=number, banner="draft_for_legal_review", fields=fields, tables=[goods], notes=notes)
    return sheet, issues


def stem(number: str) -> str:
    return "contract_" + re.sub(r"[^A-Za-z0-9._-]+", "_", number).strip("_")
