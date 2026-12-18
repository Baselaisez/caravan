from tests.helpers import PLUGIN_SCRIPTS, temp_dir  # noqa: F401
import unittest
import zipfile
from decimal import Decimal as D

from caravan.xlsx import read_sheet, sheet_names, write_workbook

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
RNS = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def build(path, sheets, rels, shared=None):
    """Hand-built Excel-style package. sheets: [(name, rid)], rels: {rid: (target, xml)}."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
        wb = "".join('<sheet name="%s" sheetId="%d" r:id="%s"/>' % (n, i + 1, r) for i, (n, r) in enumerate(sheets))
        z.writestr("xl/workbook.xml", '<workbook %s %s><sheets>%s</sheets></workbook>' % (NS, RNS, wb))
        rl = "".join('<Relationship Id="%s" Type="x/worksheet" Target="%s"/>' % (r, t) for r, (t, _) in rels.items())
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % rl)
        for r, (t, xml) in rels.items():
            z.writestr(t.lstrip("/") if t.startswith("/") else "xl/" + t, '<worksheet %s><sheetData>%s</sheetData></worksheet>' % (NS, xml))
        if shared is not None:
            z.writestr("xl/sharedStrings.xml", '<sst %s>%s</sst>' % (NS, shared))


def add_styles(path, xfs, numfmts=""):
    """Add xl/styles.xml to a package built by `build`; xfs are the numFmtId of each cellXfs entry."""
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("xl/styles.xml", '<styleSheet %s>%s<cellXfs count="%d">%s</cellXfs></styleSheet>' % (
            NS, numfmts, len(xfs), "".join('<xf numFmtId="%d"/>' % i for i in xfs)))


class XlsxTest(unittest.TestCase):
    def test_excel_date_cell_read_as_iso(self):
        with temp_dir() as d:
            p = str(d / "dates.xlsx")
            build(p, [("S", "rId1")], {"rId1": ("worksheets/sheet1.xml", (
                '<row r="1"><c r="A1" s="1"><v>46096</v></c><c r="B1" s="2"><v>46096</v></c>'
                '<c r="C1" s="0"><v>46096</v></c><c r="D1" s="3"><v>46096</v></c>'
                '<c r="E1" s="4"><v>46096.5</v></c><c r="F1" s="5"><v>12.5</v></c></row>'))})
            add_styles(p, [0, 14, 164, 165, 22, 4],
                       '<numFmts count="2"><numFmt numFmtId="164" formatCode="dd.mm.yyyy"/>'
                       '<numFmt numFmtId="165" formatCode="#,##0.00"/></numFmts>')
            self.assertEqual(read_sheet(p), [["2026-03-15", "2026-03-15", 46096, 46096, "2026-03-15T12:00:00", 12.5]])

    def test_date_format_ids(self):
        from caravan.xlsx import _is_date_format
        for i in list(range(14, 23)) + [45, 46, 47]:
            self.assertTrue(_is_date_format(i, {}), i)
        for i in (0, 1, 2, 9, 10, 13, 23, 44, 49):
            self.assertFalse(_is_date_format(i, {}), i)
        self.assertTrue(_is_date_format(170, {170: 'd "of" mmmm yyyy'}))
        self.assertFalse(_is_date_format(170, {170: "0.00 \"m\" #"}))

    def test_strict_ooxml_refused(self):
        from caravan.xlsx import StrictOoxml
        with temp_dir() as d:
            p = str(d / "strict.xlsx")
            strict = "http://purl.oclc.org/ooxml/spreadsheetml/main"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("xl/workbook.xml", '<workbook xmlns="%s" %s><sheets><sheet name="S" sheetId="1" '
                           'r:id="rId1"/></sheets></workbook>' % (strict, RNS))
                z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/'
                           'package/2006/relationships"><Relationship Id="rId1" Type="x/worksheet" '
                           'Target="worksheets/sheet1.xml"/></Relationships>')
                z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="%s"><sheetData/></worksheet>' % strict)
            for call in (read_sheet, sheet_names):
                with self.assertRaises(StrictOoxml) as cm:
                    call(p)
                self.assertIn("ordinary Excel workbook", str(cm.exception))

    def test_round_trip(self):
        with temp_dir() as d:
            p = str(d / "a.xlsx")
            write_workbook(p, [("Ürünler", [["SKU", "Açıklama", "Fiyat"],
                                            ["BL-01", "Nevresim <takım> & \"set\"", D("11.90")]])])
            self.assertEqual(sheet_names(p), ["Ürünler"])
            self.assertEqual(read_sheet(p), [["SKU", "Açıklama", "Fiyat"],
                                             ["BL-01", "Nevresim <takım> & \"set\"", 11.9]])

    def test_written_structure(self):
        with temp_dir() as d:
            p = str(d / "a.xlsx")
            write_workbook(p, [("S1", [["h"], [1, D("2.50"), None, "x"]]), ("S2", [["a"]])])
            with zipfile.ZipFile(p) as z:
                names = set(z.namelist())
                self.assertTrue({"[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                                 "xl/_rels/workbook.xml.rels", "xl/styles.xml",
                                 "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"} <= names)
                s1 = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
                self.assertIn('t="inlineStr"', s1)
                self.assertIn("<v>2.50</v>", s1)
                self.assertIn('s="1"', s1)  # bold header
                self.assertNotIn("<f>", s1)
                self.assertIn("<b/>", z.read("xl/styles.xml").decode("utf-8"))
            self.assertEqual(read_sheet(p, "S1"), [["h"], [1, 2.5, None, "x"]])
            self.assertEqual(read_sheet(p, "S2"), [["a"]])

    def test_leading_space_preserved(self):
        with temp_dir() as d:
            p = str(d / "a.xlsx")
            write_workbook(p, [("S", [["  pad  "]])])
            self.assertEqual(read_sheet(p), [["  pad  "]])

    def test_bad_sheet_name_and_type(self):
        with temp_dir() as d:
            p = str(d / "a.xlsx")
            with self.assertRaises(ValueError):
                write_workbook(p, [("a/b", [["x"]])])
            with self.assertRaises(ValueError):
                write_workbook(p, [("S", [["x\x00y"]])])
            with self.assertRaises(TypeError):
                write_workbook(p, [("S", [[object()]])])

    def test_gaps_by_reference(self):
        with temp_dir() as d:
            p = str(d / "g.xlsx")
            build(p, [("Sheet1", "rId1")],
                  {"rId1": ("worksheets/sheet1.xml",
                            '<row r="1"><c r="A1" t="inlineStr"><is><t>a</t></is></c>'
                            '<c r="C1" t="inlineStr"><is><t>c</t></is></c></row>')})
            self.assertEqual(read_sheet(p)[0], ["a", None, "c"])

    def test_excel_style_shared_strings_sheet_by_name_and_types(self):
        shared = '<si><t>alpha</t></si><si><r><t>be</t></r><r><t>ta</t></r></si><si><t xml:space="preserve"> g </t></si>'
        s_first = '<row r="1"><c r="A1"><v>1</v></c></row>'
        s_second = ('<row r="2"><c r="B2" t="s"><v>1</v></c><c r="D2" t="b"><v>1</v></c>'
                    '<c r="E2" t="b"><v>0</v></c><c r="F2"><v>3.25</v></c><c r="G2"><v>1E+3</v></c></row>'
                    '<row r="4"><c r="A4" t="s"><v>0</v></c><c r="B4" t="s"><v>2</v></c><c r="C4"/></row>')
        with temp_dir() as d:
            p = str(d / "x.xlsx")
            build(p, [("First", "rId5"), ("Second", "rId2")],
                  {"rId5": ("worksheets/sheet7.xml", s_first), "rId2": ("/xl/worksheets/sheet3.xml", s_second)},
                  shared)
            self.assertEqual(sheet_names(p), ["First", "Second"])
            self.assertEqual(read_sheet(p), [[1]])
            self.assertEqual(read_sheet(p, "Second"),
                             [[], [None, "beta", None, "TRUE", "FALSE", 3.25, 1000], [], ["alpha", " g "]])
            with self.assertRaises(ValueError):
                read_sheet(p, "Nope")


if __name__ == "__main__":
    unittest.main()
