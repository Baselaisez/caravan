"""Write the demo company's product list as an Excel file: a title row, a blank row, then the header.

    python tools/make_demo_xlsx.py OUT.xlsx

The plugin holds no binaries, so this file is generated, never committed. The header lands on row 2
(0-based), like a real price list with a title above it.
"""
import csv
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "plugins" / "caravan" / "scripts"))

from caravan import xlsx  # noqa: E402

CSV = ROOT / "plugins" / "caravan" / "examples" / "demo-company" / "products.csv"
NUMBER_COLUMNS = {"Pcs per box", "Net kg per unit", "Gross kg per box", "Unit price"}


def demo_rows():
    with open(CSV, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter=";"))
    header, body = rows[0], rows[1:]
    out = [["Demo product list"], [None], header]
    for row in body:
        cells = []
        for name, value in zip(header, row):
            if name in NUMBER_COLUMNS:
                cells.append(Decimal(value.replace(",", ".")))
            else:
                cells.append(value)  # HS codes stay text
        out.append(cells)
    return out


def main(argv):
    if len(argv) != 2:
        print("usage: python tools/make_demo_xlsx.py OUT.xlsx", file=sys.stderr)
        return 2
    xlsx.write_workbook(argv[1], [("Products", demo_rows())])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
