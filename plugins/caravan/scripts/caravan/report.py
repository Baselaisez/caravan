"""The report model: one checked structure that renders to Markdown and to neutral A4 HTML.

A report is a dict: ``kind`` (buyer, market or feasibility), ``lang`` (en or tr), ``title``, ``date``, ``verdict`` and
``sections``, which must be exactly summary, findings, analysis, recommendations, limits, in that order. Each section
holds ``items``: a ``text`` plus optional ``figures`` (label, value, unit and either source + retrieved or
``to_confirm``) and an optional ``table``. A buyer report also carries ``red_flags``, ``questions`` (each with a
``decision``), ``red_lines``, ``list_status`` and ``unresolved``. ``check`` must pass before anything is written."""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path
from typing import Dict, List, Optional

from . import market, msg
from .issues import Issue

SECTION_KEYS = ("summary", "findings", "analysis", "recommendations", "limits")
TIERS = ("VERIFIED", "MEDIUM", "LOW", "DATA GAP")
KINDS = ("buyer", "market", "feasibility")
LANGS = ("en", "tr")
BUYER_VERDICTS = ("proceed", "proceed with checks", "stop")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_URL = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)

_TEXTS: Optional[dict] = None


HAND_KEYS = ("masak", "national")  # the hand-checked list: "national"; "masak" is how reports written before Plan 4B say it


def _status_row(rep: dict, t: dict, key: str, value) -> list:
    """One row of the list-results table. The hand-checked national list (named in the report)
    gives the user's own check date, not a list date."""
    label = (rep.get("national_list") if key == "national" and isinstance(rep.get("national_list"), str)
             else t.get("list_key_" + key, key))
    m = re.fullmatch(r"checked (\d{4}-\d{2}-\d{2})", value) if key in HAND_KEYS and isinstance(value, str) else None
    if m and rep.get("lang") != "en":
        return [label, t["hand_checked"].format(date=m.group(1))]
    return [label, msg.say(value, rep["lang"])]


def texts(lang: str) -> Dict[str, str]:
    global _TEXTS
    if _TEXTS is None:
        with open(Path(__file__).parent / "data" / "report_texts.json", encoding="utf-8") as f:
            _TEXTS = json.load(f)
    return _TEXTS[lang if lang in LANGS else "en"]


def _verdict_label(rep: dict) -> str:
    verdict = str(rep.get("verdict"))
    return texts(rep.get("lang")).get("verdict_" + verdict.replace(" ", "_"), verdict)


# ---------------------------------------------------------------- check
def _is_str(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def _is_value(x) -> bool:
    return isinstance(x, (str, int)) and not isinstance(x, bool)


def check(rep) -> List[Issue]:
    """Every problem that stops a report from being written. Never raises on a malformed report."""
    issues: List[Issue] = []

    def err(code: str, message: str) -> None:
        issues.append(Issue(code, "error", message))

    if not isinstance(rep, dict):
        return [Issue("E_REPORT_SKELETON", "error", "the report is not an object")]
    kind = rep.get("kind")
    if kind not in KINDS:
        err("E_REPORT_SKELETON", "kind must be one of %s, got %r" % (", ".join(KINDS), kind))
    if rep.get("lang") not in LANGS:
        err("E_REPORT_SKELETON", "lang must be en or tr, got %r" % (rep.get("lang"),))
    if not _is_str(rep.get("title")):
        err("E_REPORT_SKELETON", "the report has no title")
    if not (isinstance(rep.get("date"), str) and _ISO_DATE.fullmatch(rep["date"])):
        err("E_REPORT_SKELETON", "date must be YYYY-MM-DD, got %r" % (rep.get("date"),))
    if not _is_str(rep.get("verdict")):
        err("E_REPORT_SKELETON", "the report has no verdict")
    elif kind == "buyer" and rep["verdict"] not in BUYER_VERDICTS:
        err("E_REPORT_SKELETON", "a buyer verdict is proceed, proceed with checks or stop, got %r" % rep["verdict"])

    sections = rep.get("sections")
    if not (isinstance(sections, list) and len(sections) == len(SECTION_KEYS)
            and all(isinstance(s, dict) and s.get("key") == k for s, k in zip(sections, SECTION_KEYS))):
        err("E_REPORT_SKELETON", "sections must be exactly %s, in that order" % ", ".join(SECTION_KEYS))
        sections = []
    for sec in sections:
        items = sec.get("items")
        if not isinstance(items, list):
            err("E_REPORT_SKELETON", "section %s has no items list" % sec["key"])
            continue
        for n, item in enumerate(items, 1):
            where = "%s item %d" % (sec["key"], n)
            if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                err("E_REPORT_SKELETON", "%s is not an object with a text" % where)
                continue
            if sec["key"] == "findings" and (kind == "buyer" or "tier" in item) and item.get("tier") not in TIERS:
                err("E_FINDING_TIER", "%s: tier must be VERIFIED, MEDIUM, LOW or DATA GAP, got %r" % (where, item.get("tier")))
            for fld in ("source", "date"):
                if "tier" in item and item.get(fld) is not None and not isinstance(item[fld], str):
                    err("E_REPORT_SKELETON", "%s: %s must be text" % (where, fld))
            _check_figures(item, where, err)
            _check_table(item, where, err)

    for name in ("red_flags", "unresolved", "sources", "red_lines", "questions"):
        if name in rep and not isinstance(rep[name], list):
            err("E_REPORT_SKELETON", "%s must be a list" % name)
    if "list_status" in rep and not isinstance(rep["list_status"], dict):
        err("E_REPORT_SKELETON", "list_status must be an object")
    if isinstance(rep.get("questions"), list):
        for n, q in enumerate(rep["questions"], 1):
            if not (isinstance(q, dict) and _is_str(q.get("question"))):
                err("E_QUESTION_DECISION", "meeting question %d has no question text and decision" % n)
            elif not _is_str(q.get("decision")):
                err("E_QUESTION_DECISION", "meeting question %d (%s) has no decision: say what the answer decides" % (n, q["question"]))
    if isinstance(rep.get("red_lines"), list):
        for n, r in enumerate(rep["red_lines"], 1):
            if not (isinstance(r, dict) and _is_str(r.get("condition")) and _is_str(r.get("why"))):
                err("E_REPORT_SKELETON", "red line %d needs a condition and why it stops the deal" % n)
    if kind == "market" and "score" in rep and (not isinstance(rep["score"], int) or isinstance(rep["score"], bool)):
        err("E_REPORT_FIGURE", "the market score must be a whole number, got %r" % (rep["score"],))
    if kind == "buyer" and rep.get("verdict") == "proceed":
        status = rep.get("list_status")
        if not isinstance(status, dict):
            status = {}
        need = ("un", "ofac", "eu", "uk")
        missing = [k for k in need if k not in status] + ([] if any(k in status for k in HAND_KEYS) else ["national"])
        if missing:
            err("E_VERDICT_CAP", "a buyer report cannot say proceed without the status of every list; missing: %s" % ", ".join(missing))
        bad = sorted(str(k) for k, v in status.items() if not (isinstance(v, str) and v.startswith("checked ")))
        if bad:
            err("E_VERDICT_CAP", "proceed is not allowed while a list is not checked: %s" % ", ".join(bad))
        if rep.get("unresolved"):
            err("E_VERDICT_CAP", "proceed is not allowed while a possible match is unresolved")
        if isinstance(rep.get("red_lines"), list) and any(isinstance(r, dict) and r.get("met") is True for r in rep["red_lines"]):
            err("E_VERDICT_CAP", "proceed is not allowed while a red line is marked met")
    return issues


def _check_figures(item: dict, where: str, err) -> None:
    figs = item.get("figures", [])
    if not isinstance(figs, list):
        err("E_REPORT_SKELETON", "%s: figures must be a list" % where)
        return
    for f in figs:
        if not isinstance(f, dict) or not _is_str(f.get("label")) or not isinstance(f.get("unit", ""), str):
            err("E_REPORT_SKELETON", "%s: a figure needs a label and a unit" % where)
            continue
        if not _is_value(f.get("value")):
            err("E_REPORT_FIGURE", "%s: figure %r: the value must be a string or an integer, never a float" % (where, f["label"]))
        if f.get("to_confirm") is not True and not (_is_str(f.get("source")) and _is_str(f.get("retrieved"))):
            err("E_REPORT_UNSOURCED", "%s: figure %r has no source and retrieved date and is not marked to confirm"
                % (where, f["label"]))


def _check_table(item: dict, where: str, err) -> None:
    if "table" not in item:
        return
    t = item["table"]
    ok = (isinstance(t, dict) and isinstance(t.get("headers"), list) and isinstance(t.get("rows"), list)
          and all(isinstance(h, str) for h in t["headers"])
          and all(isinstance(r, list) and len(r) == len(t["headers"]) for r in t["rows"]))
    if not ok:
        err("E_REPORT_SKELETON", "%s: a table needs headers and rows of the same width" % where)


# ---------------------------------------------------------------- blocks shared by both renderers
def _line(f: dict, t: dict) -> str:
    text = "%s: %s%s" % (f["label"], f["value"], (" " + f["unit"]) if f.get("unit") else "")
    if f.get("source") and f.get("retrieved"):
        text += " (" + t["source_line"].format(source=f["source"], date=f["retrieved"]) + ")"
    if f.get("to_confirm") is True and not (f.get("source") and f.get("retrieved")):
        text += " " + t["to_confirm"]
    return text


def _item_text(item: dict, t: dict) -> str:
    if "tier" in item:
        tail = ", ".join(str(x) for x in (item.get("source") or t["no_source"], item.get("date")) if x)
        return "%s: %s (%s)" % (t.get("tier_" + str(item["tier"]).replace(" ", "_"), item["tier"]), item["text"], tail)
    return item["text"]


def _sources(rep: dict) -> List[dict]:
    """Every source of the report once: the listed sources, then those of the figures and the findings."""
    out: List[dict] = []
    seen = set()

    def add(name, retrieved=None, url=None):
        if not isinstance(name, str) or not name.strip():
            return
        if not isinstance(retrieved, str):
            retrieved = None
        key = (name, retrieved)
        if key not in seen:
            seen.add(key)
            out.append({"name": name, "retrieved": retrieved if isinstance(retrieved, str) else None, "url": url})

    for s in rep.get("sources", []):
        if isinstance(s, dict):
            add(s.get("name"), s.get("retrieved"), s.get("url") if isinstance(s.get("url"), str) else None)
    for sec in rep["sections"]:
        for item in sec["items"]:
            for f in item.get("figures", []):
                if f.get("source") and f.get("retrieved"):
                    add(f["source"], f["retrieved"])
            if isinstance(item.get("table_source"), dict):
                add(item["table_source"].get("source"), item["table_source"].get("retrieved"))
            if ("tier" in item and isinstance(item.get("source"), str) and item["source"] and item["tier"] != "DATA GAP"
                    and item["source"] not in {e["name"] for e in out}):
                add(item["source"], item.get("date"))
    for e in out:
        if e["url"] is None and _URL.fullmatch(e["name"]):
            e["url"] = e["name"]
    return out


def _source_label(s: dict, with_url: bool = True) -> str:
    label = ", ".join(x for x in (s["name"], s["retrieved"]) if x)
    if with_url and s.get("url") and s["url"] != s["name"]:
        label += " (%s)" % s["url"]
    return label


def _blocks(rep: dict) -> list:
    rep = msg.localize(rep, rep["lang"])  # catalogue messages said in the report's language (a no-op in English)
    t = texts(rep["lang"])
    b: list = [("h1", rep["title"]),
               ("meta", [(t["label_date"], rep["date"]), (t["label_verdict"], _verdict_label(rep))]
                + ([(t["label_rule"], rep["verdict_basis"]["rule"])]
                   if isinstance(rep.get("verdict_basis"), dict) and rep["verdict_basis"].get("rule") else []))]
    for sec in rep["sections"]:
        key = sec["key"]
        b.append(("h2", t["section_" + key]))
        for item in sec["items"]:
            b.append(("item", _item_text(item, t), [_line(f, t) for f in item.get("figures", [])]))
            if "table" in item:
                b.append(("table", item["table"]["headers"], item["table"]["rows"]))
            ts = item.get("table_source")
            if isinstance(ts, dict) and ts.get("source") and ts.get("retrieved"):
                b.append(("p", t["source_line"].format(source=ts["source"], date=ts["retrieved"])))
        if key == "findings":
            if rep.get("list_status"):
                b.append(("h3", t["heading_list_results"]))
                b.append(("table", [t["th_list"], t["th_status"]], [_status_row(rep, t, k, v)
                                                                    for k, v in rep["list_status"].items()]))
            if rep.get("unresolved"):
                b.append(("h3", t["heading_unresolved"]))
                b.append(("list", ["%s %s: %s" % (t.get("list_key_%s" % u.get("list"), u.get("list")), u.get("ref"),
                                                    u.get("text", "")) for u in rep["unresolved"]
                                   if isinstance(u, dict)]))
            if rep.get("red_flags"):
                b.append(("h3", t["heading_red_flags"]))
                b.append(("list", [str(x) for x in rep["red_flags"]]))
        elif key == "analysis" and rep.get("red_lines"):
            b.append(("h3", t["heading_red_lines"]))
            b.append(("table", [t["th_condition"], t["th_why"]], [[r.get("condition"), r.get("why")] for r in rep["red_lines"]]))
        elif key == "recommendations" and rep.get("questions"):
            b.append(("h3", t["heading_questions"]))
            b.append(("table", [t["th_question"], t["th_decision"]], [[q.get("question"), q.get("decision")] for q in rep["questions"]]))
    srcs = _sources(rep)
    if srcs:
        b.append(("h2", t["sources_title"]))
        b.append(("sources", srcs))
    b.append(("disclaimer", t["disclaimer_market"] if rep["kind"] == "market" else t["disclaimer_legal"]))
    return b


# ---------------------------------------------------------------- Markdown
def _md(text) -> str:
    """User text for Markdown: one line, no raw HTML, no link or image syntax."""
    one = re.sub(r"\s*[\r\n]+\s*", " ", str(text)).strip()
    return one.replace("\\", "\\\\").replace("<", "&lt;").replace(">", "&gt;").replace("[", "\\[").replace("]", "\\]")


def _md_fig(line: str, lang: str) -> str:
    """A figure line; the to-confirm marker we add ourselves stays readable."""
    out = _md(line)
    marker = texts(lang)["to_confirm"]
    esc = _md(marker)
    return out[:-len(esc)] + marker if out.endswith(esc) else out


def _cell(text) -> str:
    return _md(text).replace("|", "\\|")  # _md has already escaped the backslashes


def render_markdown(rep: dict) -> str:
    out: List[str] = []
    prev = None

    def gap() -> None:
        if out and out[-1] != "":
            out.append("")

    for blk in _blocks(rep):
        kind = blk[0]
        if kind == "h1":
            out += ["# " + _md(blk[1])]
        elif kind == "meta":
            gap()
            out += ["- **%s:** %s" % (_md(k), _md(v)) for k, v in blk[1]]
        elif kind in ("h2", "h3"):
            gap()
            out += [("## " if kind == "h2" else "### ") + _md(blk[1]), ""]
        elif kind == "item":
            if prev != "item":
                gap()
            out.append("- " + _md(blk[1]))
            out += ["  - " + _md_fig(f, rep["lang"]) for f in blk[2]]
        elif kind == "p":
            gap()
            out.append(_md(blk[1]))
        elif kind == "list":
            gap()
            out += ["- " + _md(x) for x in blk[1]]
        elif kind == "table":
            gap()
            out.append("| " + " | ".join(_cell(h) for h in blk[1]) + " |")
            out.append("|" + "|".join(" --- " for _ in blk[1]) + "|")
            out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in blk[2]]
        elif kind == "sources":
            gap()
            out += ["- " + _md(_source_label(s)) for s in blk[1]]
        elif kind == "disclaimer":
            gap()
            out += ["---", "", _md(blk[1])]
        prev = kind
    return "\n".join(out).rstrip("\n") + "\n"


# ---------------------------------------------------------------- HTML
_CSS = """
/* A4 portrait */
@page { size: A4 portrait; margin: 14mm; }
* { box-sizing: border-box; }
body { margin: 0; font-family: Arial, Helvetica, sans-serif; font-size: 10pt; line-height: 1.4; color: #1b1b1b; }
.page { max-width: 182mm; margin: 0 auto; }
h1 { font-size: 16pt; margin: 0 0 3mm; border-bottom: 2px solid #2f3b45; padding-bottom: 2mm; }
h2 { font-size: 11.5pt; margin: 6mm 0 2mm; color: #2f3b45; }
h3 { font-size: 10pt; margin: 4mm 0 1mm; }
.meta { margin: 0 0 3mm; }
.meta div { margin: .5mm 0; }
ul { margin: 1mm 0 2mm; padding-left: 5mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 3mm; }
th { background: #2f3b45; color: #fff; text-align: left; font-size: 9pt; padding: 1mm 1.5mm; }
td { border-bottom: 1px solid #ccc; padding: 1mm 1.5mm; vertical-align: top; overflow-wrap: anywhere; }
tr { page-break-inside: avoid; }
.disclaimer { margin-top: 8mm; border-top: 1px solid #888; padding-top: 2mm; font-style: italic; }
""".strip()


def _href(url: Optional[str]) -> Optional[str]:
    return url if isinstance(url, str) and _URL.fullmatch(url) else None


def render_html(rep: dict) -> str:
    h = escape
    t = texts(rep["lang"])
    body: List[str] = []
    for blk in _blocks(rep):
        kind = blk[0]
        if kind == "h1":
            body.append("<h1>%s</h1>" % h(str(blk[1])))
        elif kind == "meta":
            body.append('<div class="meta">%s</div>' % "".join("<div><strong>%s:</strong> %s</div>" % (h(str(k)), h(str(v)))
                                                              for k, v in blk[1]))
        elif kind in ("h2", "h3"):
            body.append("<%s>%s</%s>" % (kind, h(str(blk[1])), kind))
        elif kind == "item":
            figs = "".join("<li>%s</li>" % h(f) for f in blk[2])
            body.append("<ul><li>%s%s</li></ul>" % (h(str(blk[1])), ("<ul>%s</ul>" % figs) if figs else ""))
        elif kind == "p":
            body.append("<p>%s</p>" % h(str(blk[1])))
        elif kind == "list":
            body.append("<ul>%s</ul>" % "".join("<li>%s</li>" % h(str(x)) for x in blk[1]))
        elif kind == "table":
            head = "".join("<th>%s</th>" % h(str(x)) for x in blk[1])
            rows = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % h(str(c)) for c in row) for row in blk[2])
            body.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, rows))
        elif kind == "sources":
            lis = []
            for s in blk[1]:
                url = _href(s["url"])
                label = h(_source_label(s, with_url=not url))
                lis.append('<li><a href="%s">%s</a></li>' % (h(url, quote=True), label) if url else "<li>%s</li>" % label)
            body.append("<ul>%s</ul>" % "".join(lis))
        elif kind == "disclaimer":
            body.append('<p class="disclaimer">%s</p>' % h(str(blk[1])))
    return ('<!DOCTYPE html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n<title>%s</title>\n<style>\n%s\n</style>\n'
            '</head>\n<body>\n<div class="page">\n%s\n</div>\n</body>\n</html>\n'
            % (h(rep["lang"], quote=True), h(str(rep["title"])), _CSS, "\n".join(body)))


# ---------------------------------------------------------------- the market report
def _s(value):
    """A figure value: text or a whole number, never a float."""
    if value is None or isinstance(value, bool) or isinstance(value, float):
        raise ValueError("not a figure value: %r" % (value,))
    return value if isinstance(value, (int, str)) else str(value)


def market_report(screen: dict, lang: str = "en", date: Optional[str] = None) -> dict:
    """The report for a ``market screen`` result. Raises ValueError when ``screen`` is not one."""
    try:
        return _market_report(screen, lang if lang in LANGS else "en", date)
    except (KeyError, TypeError, AttributeError, ArithmeticError, IndexError) as exc:
        raise ValueError("this is not a market screen result (%s: %s)" % (type(exc).__name__, exc)) from None


def _market_report(screen: dict, lang: str, date: Optional[str]) -> dict:
    if not isinstance(screen, dict):
        raise TypeError("not an object")
    t = texts(lang)
    rules = market._rules()
    rep_c, org, hs = str(screen["reporter"]), str(screen["origin"]), str(screen["hs"])
    fig, sc, mir = screen["figures"], screen["score"], screen["mirror"]
    fc = screen.get("forecast")
    score, verdict = sc["score"], str(sc["verdict"])
    cut = rules["cutoffs"]
    srcs = [s for s in screen.get("sources", []) if isinstance(s, dict)]
    stamps = sorted(str(s["retrieved_at"])[:10] for s in srcs if s.get("retrieved_at"))
    retrieved = stamps[-1] if stamps else None
    year = fig.get("latest_year")

    def f(label, value, unit=""):
        base = {"label": label, "value": _s(value), "unit": unit}
        if retrieved:
            base.update(source="UN Comtrade", retrieved=retrieved)
        else:
            base["to_confirm"] = True
        return base

    summary = [{"text": t["market_summary_1"].format(hs=hs, reporter=rep_c, origin=org, score=score, strong=cut["strong"],
                                                     conditional=cut["conditional"], verdict=t["verdict_" + verdict])}]
    if fig.get("size_usd") is not None and year is not None:
        summary.append({"text": t["market_summary_2"].format(hs=hs, reporter=rep_c, year=year),
                        "figures": [f(t["lbl_size_year"].format(year=year), fig["size_usd"], "USD")]})

    findings = []
    series = fig.get("series") or {}
    if series:
        findings.append({"text": t["market_findings_series"].format(hs=hs, reporter=rep_c),
                         "figures": [f(t["lbl_size_year"].format(year=y), series[y], "USD") for y in sorted(series, key=int)]})
    if fig.get("shares"):
        findings.append({"text": t["market_findings_shares"].format(reporter=rep_c, year=year),
                         "figures": [f(k, v, "%") for k, v in fig["shares"].items()]})
    prices = [f(k, v, "USD/kg") for k, v in (fig.get("unit_prices") or {}).items() if v is not None]
    if fig.get("market_unit_price") is not None:
        prices.append(f(t["lbl_market_price"], fig["market_unit_price"], "USD/kg"))
    if prices:
        findings.append({"text": t["market_findings_prices"].format(year=year), "figures": prices})

    analysis = []
    if fig.get("cagr_percent") is not None and fig.get("cagr_years"):
        first, last = fig["cagr_years"][0], fig["cagr_years"][-1]
        analysis.append({"text": t["market_cagr"].format(first=first, last=last),
                         "figures": [f(t["lbl_cagr"], fig["cagr_percent"], "%")]})
    if fig.get("hhi") is not None:
        analysis.append({"text": t["market_hhi"].format(year=year, band=t.get("band_" + str(fig.get("hhi_band")), fig.get("hhi_band"))),
                         "figures": [f(t["lbl_hhi"], fig["hhi"])]})
    origin_figs = []
    if fig.get("origin_share_percent") is not None:
        origin_figs.append(f(t["lbl_origin_share"], fig["origin_share_percent"], "%"))
    if fig.get("origin_position_percent") is not None:
        origin_figs.append(f(t["lbl_origin_position"], fig["origin_position_percent"], "%"))
    if origin_figs:
        analysis.append({"text": t["market_origin"].format(origin=org, year=year), "figures": origin_figs})

    rows = []
    for key, rule in rules["factors"].items():
        fac = sc["factors"][key]
        inp = "-" if fac.get("input") is None else str(fac["input"])
        if fac.get("missing"):
            inp = t["market_factor_missing"].format(input=inp, neutral=rules["neutral"])
        rows.append([t["factor_" + key], str(fac["weight"]), t["rule_" + key].format(**rule), inp, str(fac["points"])])
    table_item = {"text": t["market_factors"].format(strong=cut["strong"], conditional=cut["conditional"]),
                  "table": {"headers": [t["th_factor"], t["th_weight"], t["th_rule"], t["th_input"], t["th_points"]],
                            "rows": rows}}
    if retrieved:
        table_item["table_source"] = {"source": "UN Comtrade", "retrieved": retrieved}
    analysis.append(table_item)

    if fc:
        ys = sorted(fc["years"], key=int)
        analysis.append({"text": t["market_forecast"].format(first=ys[0], last=ys[-1], growth=fc["implied_growth_percent"],
                                                             r2=fc["r2"]),
                         "figures": [f(t["lbl_trend"].format(year=y), fc["years"][y], "USD") for y in ys]
                         + [f(t["lbl_trend_growth"], fc["implied_growth_percent"], "%"), f(t["lbl_r2"], fc["r2"])]})
    else:
        analysis.append({"text": t["market_forecast_missing"]})
    if mir.get("gap_percent") is not None:
        analysis.append({"text": t["market_mirror"].format(year=year),
                         "figures": [f(t["lbl_gap"], mir["gap_percent"], "%")]})
        analysis.append({"text": t["market_mirror_flagged"] if mir.get("flag") else t["market_mirror_ok"]})
    else:
        analysis.append({"text": t["market_mirror_missing"]})
    if sc.get("user_price_note"):
        analysis.append({"text": t["market_user_price"].format(note=msg.say(sc["user_price_note"], lang))})

    recs = [{"text": t["market_rec_" + verdict]}]
    if mir.get("flag"):
        recs.append({"text": t["market_rec_mirror"]})

    limits = [{"text": str(g)} for g in screen.get("gaps", [])]
    limits += [{"text": str(w.get("message", w))} for w in screen.get("warnings", []) if isinstance(w, dict)]
    limits += [{"text": t["market_limits_1"]}, {"text": t["market_limits_2"]}]

    return {"kind": "market", "lang": lang, "title": t["market_title"].format(hs=hs, reporter=rep_c),
            "date": str(date or screen["date"]), "verdict": verdict,
            "sections": [{"key": k, "items": v} for k, v in zip(SECTION_KEYS, (summary, findings, analysis, recs, limits))],
            "score": score}
