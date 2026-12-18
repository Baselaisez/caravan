import io
import unittest

from tests import helpers  # noqa: F401  (puts the engine on the path)

from caravan import xmlsafe


class XmlSafeTest(unittest.TestCase):
    def test_xmlsafe_doctype_and_utf16(self):
        bodies = [b"<?xml version='1.0'?><!DOCTYPE a [<!ENTITY x 'y'>]><a/>",
                  b"<?xml version='1.0'?><!doctype a><a/>",
                  b"<a><!entity x 'y'></a>",
                  "<?xml version='1.0'?><!DOCTYPE a><a/>".encode("utf-16"),  # BOM
                  "<a><!entity x 'y'></a>".encode("utf-16-le"),  # no BOM
                  "<a><!ENTITY x 'y'></a>".encode("utf-16-be"),
                  b"x" * 1000 + b"<!DocType a>"]
        for body in bodies:
            with self.assertRaises(ValueError, msg=repr(body[:30])):
                xmlsafe.check(body)

    def test_clean_files_pass(self):
        xmlsafe.check(b"<?xml version='1.0' encoding='UTF-8'?><Tarih_Date/>")
        xmlsafe.check("<a/>".encode("utf-16"))
        xmlsafe.check(b"")

    def test_doctype_after_a_lot_of_comments_is_refused(self):
        pad = b"<!-- " + b"x" * 70000 + b" -->"
        body = b"<?xml version='1.0'?>" + pad + b"<!DOCTYPE a [<!ENTITY x 'y'>]><a>&x;</a>"
        with self.assertRaises(ValueError):
            xmlsafe.check(body)
        with self.assertRaises(ValueError):
            xmlsafe.check(body.decode("latin-1").encode("utf-16"))

    def test_padded_doctype_refused_by_fx(self):
        from caravan import fx
        pad = b"<!-- " + b"x" * 70000 + b" -->"
        body = b"<?xml version='1.0'?>" + pad + b"<!DOCTYPE a [<!ENTITY x 'y'>]><Tarih_Date Tarih='05.12.2026'/>"
        for parse in (fx.parse_tcmb, fx.parse_ecb):
            with self.assertRaises(fx.RateFileInvalid):
                parse(body)

    def test_guard_refuses_padded_doctype_when_streaming(self):
        body = b"<a>" + b"<!-- " + b"x" * 200000 + b" -->" + b"<!DOCTYPE a><b/></a>"
        g = xmlsafe.guard(io.BytesIO(body))
        with self.assertRaises(ValueError):
            while g.read(16 * 1024):
                pass

    def test_guard_sees_a_keyword_split_across_chunks(self):
        for word in (b"<!DOCTYPE", b"<!entity", "<!DOCTYPE".encode("utf-16-le"), "<!ENTITY".encode("utf-32-be")):
            for cut in range(1, len(word)):
                body = b"a" * 100 + word + b"b" * 100
                pos = 100 + cut
                g = xmlsafe.guard(io.BytesIO(body))
                with self.assertRaises(ValueError, msg=(word, cut)):
                    g.read(pos)
                    g.read(1000)

    def test_guard_passes_a_clean_stream_through_iterparse(self):
        import xml.etree.ElementTree as ET
        body = b"<a>" + b"<b>1</b>" * 20000 + b"</a>"
        count = sum(1 for _, el in ET.iterparse(xmlsafe.guard(io.BytesIO(body))) if el.tag == "b")
        self.assertEqual(count, 20000)

    def test_guard_stream_of_a_doctype_stops_iterparse(self):
        import xml.etree.ElementTree as ET
        body = b"<a>" + b"<b>1</b>" * 20000 + b"<!DOCTYPE z>" + b"</a>"
        with self.assertRaises(ValueError):
            for _ in ET.iterparse(xmlsafe.guard(io.BytesIO(body))):
                pass

    def test_entity_guard_utf16(self):
        from caravan import fx
        for body in ("<?xml version='1.0'?><!DOCTYPE a [<!entity x 'y'>]><Tarih_Date/>".encode("utf-16"),
                     b"<!DOCTYPE a><Tarih_Date/>"):
            with self.assertRaises(fx.RateFileInvalid):
                fx.parse_tcmb(body)
            with self.assertRaises(fx.RateFileInvalid):
                fx.parse_ecb(body)


if __name__ == "__main__":
    unittest.main()
