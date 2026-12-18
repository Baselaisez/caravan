"""Shared test helpers. Later tasks add more here."""
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS = ROOT / "plugins" / "caravan" / "scripts"
if str(PLUGIN_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))


@contextmanager
def temp_dir():
    with tempfile.TemporaryDirectory() as name:
        yield Path(name)


def write_lf(path, text):
    """Write UTF-8 text with LF line ends on every OS (Path.write_text's newline= needs Python 3.10)."""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def bank(**overrides):
    """A fictional USD bank account (Turkish exporters hold USD accounts with TR IBANs) with a valid IBAN."""
    from caravan.profile import BankAccount
    fields = dict(bank="Örnek Banka", branch=None, iban="TR24 0000 0000 0000 0000 0123 45",
                  swift=None, currency="USD")
    fields.update(overrides)
    return BankAccount(**fields)


def demo_profile(**overrides):
    """The fictional demo company; passes validate_profile with no issues."""
    from caravan.profile import Profile
    fields = dict(
        name="Kurmaca Ev Tekstili A.Ş.",
        address_lines=["Örnek Mah. Deneme Cad. No: 1", "34000 İstanbul"],
        country="TR", tax_office="Örnek VD", tax_id="0000000000",
        phone=None, email="info@example.invalid", website=None,
        banks=[bank()], logo_path=None, brand_colour="#6B2E4F")
    fields.update(overrides)
    return Profile(**fields)


def codes(issues):
    return [i.code for i in issues]


def demo_doc(line_overrides=None, **overrides):
    """The fictional demo proforma. `overrides` replace top-level fields;
    `line_overrides={index: {field: value}}` replace fields of single lines (0-based)."""
    from decimal import Decimal as D
    from caravan.docmodel import DocInput, DocLine, Party

    def line(no, sku, desc, hs, qty, price, boxes, per_box, net, gross):
        return DocLine(no=no, sku=sku, description=desc, hs_code=hs, qty=D(qty), unit="pcs",
                       unit_price=D(price), boxes=boxes, pcs_per_box=per_box,
                       net_kg=D(net), gross_kg=D(gross), origin="TR")

    lines = [
        line(1, "BL-200220", "Bed linen set, cotton, 200×220", "630221", "1200", "11.90", 120, 10, "1920", "2040"),
        line(2, "TC-160220", "Tablecloth, cotton, 160×220", "630251", "800", "8.70", 40, 20, "720", "768"),
        line(3, "TS-4", "Towel set, terry, 4 pcs", "630260", "600", "9.05", 50, 12, "840", "880"),
    ]
    for idx, fields in (line_overrides or {}).items():
        for k, v in fields.items():
            setattr(lines[idx], k, v)
    fields = dict(
        kind="proforma", doc_id="demo-proforma",
        buyer=Party("Xayoliy Savdo MChJ", ["Tashkent"], "UZ"),
        currency="USD", incoterm="CIP", named_place="Tashkent", mode="road", place_is_inland=True,
        lines=lines, freight=D("1050.00"), insurance=D("120.00"),
        payment_terms="30 % advance, 70 % against documents", validity_days=30,
        langs=["en"], issue_date="2026-12-05", legal_invoice=None, ref=None, notes=[])
    fields.update(overrides)
    return DocInput(**fields)


def codes_for(doc):
    from caravan.checks import check
    from caravan.docmodel import compute_totals
    return codes(check(doc, compute_totals(doc)))


class CliResult:
    def __init__(self, code, json, stderr=""):
        self.code = code
        self.json = json
        self.stderr = stderr


def run_cli(*args, env=None, cwd=None):
    """Run caravan_cli.py in a subprocess; return CliResult(code, json) with the one JSON object on stdout."""
    import json as _json
    import os
    import subprocess
    full_env = dict(os.environ)
    full_env.update(env or {})
    proc = subprocess.run([sys.executable, str(PLUGIN_SCRIPTS / "caravan_cli.py")] + [str(a) for a in args],
                          cwd=str(cwd) if cwd else None, env=full_env, capture_output=True)
    out = proc.stdout.decode("utf-8")
    return CliResult(proc.returncode, _json.loads(out) if out.strip() else None,
                     proc.stderr.decode("utf-8", "replace"))
