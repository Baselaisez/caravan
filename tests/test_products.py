import unittest
from decimal import Decimal as D

from tests.helpers import temp_dir
from caravan import xlsx
from caravan.products import Product, import_products, load_products, save_products

HEAD = ["Ürün Kodu", "Açıklama", "GTİP", "Koli içi adet", "Birim Fiyat"]


def make_xlsx(d, rows, name="p.xlsx"):
    path = d / name
    xlsx.write_workbook(path, [("Sheet1", rows)])
    return str(path)


def make_csv(d, text, name="p.csv"):
    path = d / name
    path.write_bytes(text.encode("utf-8"))
    return str(path)


class ProductTests(unittest.TestCase):
    def test_header_not_on_first_row(self):
        with temp_dir() as d:
            p = make_xlsx(d, [["ÜRÜN LİSTESİ 2026"], [], HEAD, ["A1", "Havlu", "630221", 6, D("1.5")]])
            r = import_products(p)
            self.assertEqual(r.header_row, 2)
            self.assertEqual(r.mapping_used["hs_code"], "GTİP")
            self.assertEqual(r.products[0].sku, "A1")
            self.assertEqual(r.products[0].pcs_per_box, 6)
            self.assertEqual(r.products[0].unit, "pcs")

    def test_hs_numeric_cells(self):
        with temp_dir() as d:
            p = make_xlsx(d, [HEAD,
                              ["A1", "Havlu", 630221, 6, D("1.5")],
                              ["A2", "Süt", 40110, 6, D("2.5")],
                              ["A3", "Bez", D("6302.1"), 6, D("3.5")]])
            r = import_products(p)
            self.assertEqual([x.hs_code for x in r.products], ["630221", "040110", None])
            self.assertEqual([i.code for i in r.issues], ["W_HS_LEADING_ZERO", "W_HS_NUMERIC_AMBIGUOUS"])
            self.assertEqual([i.line for i in r.issues], [3, 4])

    def test_hs_text_cells(self):
        with temp_dir() as d:
            p = make_csv(d, "sku;description;hs code\nA1;Havlu;6302.21.00\nA2;Bez;123\n")
            r = import_products(p)
            self.assertEqual([x.hs_code for x in r.products], ["63022100", "123"])
            self.assertEqual([i.code for i in r.issues], ["W_HS_LENGTH"])

    def test_tr_price_text_column(self):
        with temp_dir() as d:
            p = make_csv(d, "Ürün Kodu;Açıklama;Birim Fiyat\nA1;Havlu;11,90\nA2;Bez;8,70\nA3;Çarşaf;1.009,05\n")
            r = import_products(p)
            self.assertEqual([x.unit_price for x in r.products], [D("11.90"), D("8.70"), D("1009.05")])
            self.assertEqual(r.issues, [])

    def test_ambiguous_price_column_is_an_error(self):
        with temp_dir() as d:
            p = make_csv(d, "Ürün Kodu;Açıklama;Birim Fiyat\nA1;Havlu;3.000\nA2;Bez;4.500\n")
            r = import_products(p)
            self.assertEqual([i.code for i in r.issues], ["E_AMBIGUOUS_NUMBERS"])
            self.assertIn("Birim Fiyat", r.issues[0].message)
            self.assertEqual([x.unit_price for x in r.products], [None, None])

    def test_duplicate_sku_and_missing_description(self):
        with temp_dir() as d:
            p = make_csv(d, "sku,description\nA1,Havlu\nA1,Bez\nA3,\n")
            r = import_products(p)
            self.assertEqual([i.code for i in r.issues], ["E_DUPLICATE_SKU", "E_NO_DESCRIPTION"])

    def test_explicit_mapping_overrides(self):
        with temp_dir() as d:
            p = make_csv(d, "x1,x2\nA1,Havlu\n")
            r = import_products(p, mapping={"sku": "x1", "description": "x2"})
            self.assertEqual(r.products[0].description, "Havlu")

    def test_fractional_pcs_per_box_is_none(self):
        with temp_dir() as d:
            p = make_csv(d, "sku,description,pcs per box\nA1,Havlu,2.5\n")
            self.assertIsNone(import_products(p).products[0].pcs_per_box)

    def test_fractional_pcs_per_box_warns_with_row_number(self):
        with temp_dir() as d:
            p = make_csv(d, "sku,description,pcs per box\nA1,Havlu,6\nA2,Nevresim,2.5\n")
            r = import_products(p)
            self.assertEqual([(i.code, i.severity, i.line) for i in r.issues], [("W_PCS_PER_BOX_NOT_WHOLE", "warning", 3)])
            self.assertEqual([x.pcs_per_box for x in r.products], [6, None])

    def test_quoted_newline_in_description(self):
        with temp_dir() as d:
            p = make_csv(d, 'Ürün Kodu;Açıklama\nA1;"Nevresim takımı\nçift kişilik"\nA2;Havlu\n')
            r = import_products(p)
            self.assertEqual([x.sku for x in r.products], ["A1", "A2"])
            self.assertEqual(r.products[0].description, "Nevresim takımı\nçift kişilik")
            self.assertEqual(r.issues, [])

    def test_cp1254_csv_is_read_with_warning(self):
        with temp_dir() as d:
            path = d / "t.csv"
            path.write_bytes("Ürün Kodu;Açıklama;GTİP\nA1;şğıİ havlu;630221\n".encode("cp1254"))
            r = import_products(str(path), legacy_encoding="cp1254")
            self.assertEqual(r.products[0].description, "şğıİ havlu")
            self.assertEqual(r.mapping_used["hs_code"], "GTİP")
            self.assertEqual([i.code for i in r.issues], ["W_CSV_ENCODING"])
            self.assertIn("cp1254", r.issues[0].message)

    def test_legacy_csv_without_a_pack_asks_for_utf8(self):
        with temp_dir() as d:
            path = d / "t.csv"
            path.write_bytes("sku;description\nA1;полотенце\n".encode("cp1251"))
            r = import_products(str(path))
            self.assertEqual([i.code for i in r.issues], ["E_CSV_ENCODING"])
            self.assertIn("CSV UTF-8", r.issues[0].message)
            self.assertEqual(r.products, [])

    def test_cp1251_csv_reads_when_the_pack_says_so(self):
        with temp_dir() as d:
            path = d / "t.csv"
            path.write_bytes("sku;description\nA1;полотенце\n".encode("cp1251"))
            r = import_products(str(path), legacy_encoding="cp1251")
            self.assertEqual(r.products[0].description, "полотенце")
            self.assertEqual([i.code for i in r.issues], ["W_CSV_ENCODING"])
            self.assertIn("cp1251", r.issues[0].message)

    def test_utf8_bom_csv_has_no_encoding_issue(self):
        with temp_dir() as d:
            path = d / "t.csv"
            path.write_bytes("﻿Ürün Kodu;Açıklama\nA1;Havlu\n".encode("utf-8"))
            r = import_products(str(path))
            self.assertEqual(r.products[0].sku, "A1")
            self.assertEqual(r.issues, [])

    def test_undecodable_csv_is_an_error(self):
        with temp_dir() as d:
            path = d / "t.csv"
            path.write_bytes(b"sku;description\nA1;\x81\x8d\n")
            r = import_products(str(path))
            self.assertEqual([i.code for i in r.issues], ["E_CSV_ENCODING"])
            self.assertEqual(r.products, [])

    def test_no_header_is_an_error(self):
        with temp_dir() as d:
            p = make_csv(d, "foo,bar\n1,2\n")
            self.assertIn("E_NO_HEADER", [i.code for i in import_products(p).issues])

    def test_products_round_trip(self):
        with temp_dir() as d:
            item = Product(sku="A1", description="Örnek", hs_code="040110", unit="pcs", pcs_per_box=6,
                           net_kg_per_unit=D("0.250"), gross_kg_per_box=None, unit_price=D("1009.05"),
                           currency="TRY", origin="TR")
            save_products(d, [item])
            self.assertEqual(load_products(d), [item])


if __name__ == "__main__":
    unittest.main()
