import hashlib
import json
import socket
import time
import traceback
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from tests.helpers import temp_dir

from caravan import fetch

URL = "https://www.tcmb.gov.tr/kurlar/today.xml"


class FakeResponse:
    def __init__(self, body=b"<x/>", status=200, url=URL, headers=None, delay=0.0):
        self.body, self.status, self._url = body, status, url
        self.headers = headers or {}
        self.delay = delay

    def read(self, n=-1):
        if self.delay:
            time.sleep(self.delay)
        if n is None or n < 0:
            n = len(self.body)
        chunk, self.body = self.body[:n], self.body[n:]
        return chunk

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_for(response=None, exc=None):
    def opener(request, timeout=None):
        if exc is not None:
            raise exc
        return response
    return opener


class StreamResponse(FakeResponse):
    """A body made chunk by chunk, so a huge one is never held in memory."""
    def __init__(self, total, url=URL):
        super().__init__(b"", 200, url)
        self.left, self.served = total, 0

    def read(self, n=-1):
        n = min(n if n and n > 0 else 65536, self.left)
        self.left -= n
        self.served += n
        return b"x" * n


class Recorder:
    """An opener that answers from a list and records every request it was asked."""
    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


def redirect(location, status=302):
    return FakeResponse(b"", status, headers={"Location": location})


class DownloadTest(unittest.TestCase):
    def test_download_ok(self):
        with temp_dir() as tmp:
            dest = tmp / "sub" / "f.xml"
            out = fetch.download(URL, dest, opener=opener_for(FakeResponse(b"<x/>")))
            self.assertEqual(out, dest)
            self.assertEqual(dest.read_bytes(), b"<x/>")
            meta = json.loads((tmp / "sub" / "f.xml.meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["sha256"], hashlib.sha256(b"<x/>").hexdigest())
            self.assertEqual((meta["url"], meta["bytes"]), (URL, 4))
            self.assertIn("retrieved_at", meta)

    def test_download_errors(self):
        cases = [opener_for(exc=urllib.error.URLError("tls failure")),
                 opener_for(exc=socket.timeout("timed out")),
                 opener_for(FakeResponse(status=404)),
                 opener_for(FakeResponse(b"")),
                 opener_for(FakeResponse(b"x" * (5 * 1024 * 1024 + 1)))]
        for opener in cases:
            with temp_dir() as tmp:
                dest = tmp / "f.xml"
                with self.assertRaises(fetch.FetchError):
                    fetch.download(URL, dest, opener=opener)
                self.assertFalse(dest.exists())

    def test_download_exactly_5mb_ok(self):
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f.xml", opener=opener_for(FakeResponse(b"x" * (5 * 1024 * 1024))))
            self.assertEqual((tmp / "f.xml").stat().st_size, 5 * 1024 * 1024)

    def test_download_redirect(self):
        for final in ("http://www.tcmb.gov.tr/kurlar/today.xml", "https://other.example/x"):
            with temp_dir() as tmp:
                with self.assertRaises(fetch.FetchError):
                    fetch.download(URL, tmp / "f.xml", opener=opener_for(FakeResponse(url=final)))
                self.assertFalse((tmp / "f.xml").exists())

    def test_download_refuses_plain_http(self):
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download("http://www.tcmb.gov.tr/x", tmp / "f", opener=opener_for(FakeResponse()))


class StreamingTest(unittest.TestCase):
    def test_streams_over_cap_fails(self):
        resp = StreamResponse(6 * 1024 * 1024)
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download(URL, tmp / "f.xml", opener=opener_for(resp), max_bytes=5 * 1024 * 1024)
            self.assertEqual(list(tmp.iterdir()), [])  # no file, no temp file, no meta
        self.assertLess(resp.served, 5 * 1024 * 1024 + 2 * 65536)  # stopped near the cap, did not read it all

    def test_deadline(self):
        slow = FakeResponse(b"x" * 300000, delay=0.05)
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError) as cm:
                fetch.download(URL, tmp / "f.xml", opener=opener_for(slow), deadline=0.1)
            self.assertIn("deadline", str(cm.exception))
            self.assertEqual(list(tmp.iterdir()), [])


class SlowResponse(FakeResponse):
    """Sends small pieces slowly, and offers read1 like a real HTTP response (read would wait for a full chunk)."""
    def __init__(self, piece=10, pause=0.03, url=URL):
        super().__init__(b"", 200, url)
        self.piece, self.pause, self.reads = piece, pause, 0

    def read(self, n=-1):
        raise AssertionError("read() waits for a full chunk; read1() must be used")

    def read1(self, n=-1):
        self.reads += 1
        time.sleep(self.pause)
        return b"x" * self.piece


class SlowSenderTest(unittest.TestCase):
    def test_slow_trickle_stops_at_the_deadline(self):
        resp = SlowResponse()
        started = time.monotonic()
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError) as cm:
                fetch.download(URL, tmp / "f", opener=opener_for(resp), deadline=0.2, timeout=1)
            self.assertIn("deadline", str(cm.exception))
            self.assertEqual(list(tmp.iterdir()), [])
        self.assertLess(time.monotonic() - started, 0.2 + 1)  # bounded by deadline + timeout
        self.assertGreater(resp.reads, 1)

    def test_read_is_armed_with_the_time_left(self):
        armed = []
        with mock.patch.object(fetch, "_arm_timeout", side_effect=lambda r, t: armed.append(t)):
            with temp_dir() as tmp:
                fetch.download(URL, tmp / "f", opener=opener_for(FakeResponse(b"x" * 200000)), deadline=50, timeout=20)
        self.assertGreater(len(armed), 2)
        self.assertTrue(all(0 < t <= 20 for t in armed))


class RedirectTest(unittest.TestCase):
    def test_3xx_without_location_is_a_fetch_error(self):
        err = urllib.error.HTTPError(URL, 302, "Found", {}, None)
        for answer in (FakeResponse(b"", 302), err, FakeResponse(b"", 302, headers={"Location": ""})):
            rec = Recorder(answer, FakeResponse(b"data"))
            with temp_dir() as tmp:
                with self.assertRaises(fetch.FetchError):
                    fetch.download(URL, tmp / "f.xml", opener=rec)
                self.assertEqual(list(tmp.iterdir()), [])
            self.assertEqual(len(rec.requests), 1)

    def test_3xx_without_location_after_a_followed_hop(self):
        # status of the earlier hop must not leak into the next one
        rec = Recorder(redirect("/a"), urllib.error.HTTPError(URL, 302, "Found", {}, None))
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download(URL, tmp / "f.xml", opener=rec)
        self.assertEqual(len(rec.requests), 2)

    def test_redirect_as_http_error_with_location_is_followed(self):
        err = urllib.error.HTTPError(URL, 302, "Found", {"Location": "/b"}, None)
        rec = Recorder(err, FakeResponse(b"data", url="https://www.tcmb.gov.tr/b"))
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f.xml", opener=rec)
            self.assertEqual((tmp / "f.xml").read_bytes(), b"data")

    def test_redirect_to_listed_host_followed(self):
        rec = Recorder(redirect("https://files.example.org/signed/abc"), FakeResponse(b"data", url="https://files.example.org/signed/abc"))
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f.xml", opener=rec, redirect_hosts=("files.example.org",))
            self.assertEqual((tmp / "f.xml").read_bytes(), b"data")
        self.assertEqual([r.full_url for r in rec.requests], [URL, "https://files.example.org/signed/abc"])

    def test_redirect_same_host_followed_relative(self):
        rec = Recorder(redirect("/kurlar/new.xml", 301), FakeResponse(b"data", url="https://www.tcmb.gov.tr/kurlar/new.xml"))
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f.xml", opener=rec)
        self.assertEqual(rec.requests[1].full_url, "https://www.tcmb.gov.tr/kurlar/new.xml")

    def test_redirect_to_other_host_refused_before_request(self):
        rec = Recorder(redirect("https://evil.example/x"), FakeResponse(b"data"))
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError) as cm:
                fetch.download(URL, tmp / "f.xml", opener=rec, redirect_hosts=("files.example.org",))
            self.assertIn("evil.example", str(cm.exception))
            self.assertIn("browser", str(cm.exception))  # names the manual-download path
            self.assertEqual(list(tmp.iterdir()), [])
        self.assertEqual(len(rec.requests), 1)  # the second request was never made

    def test_redirect_to_http_refused(self):
        rec = Recorder(redirect("http://www.tcmb.gov.tr/x"), FakeResponse(b"data"))
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download(URL, tmp / "f.xml", opener=rec)
        self.assertEqual(len(rec.requests), 1)

    def test_redirect_as_http_error(self):
        err = urllib.error.HTTPError(URL, 302, "Found", {"Location": "https://evil.example/x"}, None)
        rec = Recorder(err, FakeResponse(b"data"))
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download(URL, tmp / "f.xml", opener=rec)
        self.assertEqual(len(rec.requests), 1)

    def test_too_many_hops(self):
        rec = Recorder(*[redirect("/a%d" % i) for i in range(5)])
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError):
                fetch.download(URL, tmp / "f.xml", opener=rec)
        self.assertEqual(len(rec.requests), 4)  # the first request plus 3 hops

    def test_default_opener_does_not_follow(self):
        # the real opener must hand a 3xx back instead of following it
        handler = fetch._NoRedirect()
        req = urllib.request.Request(URL)
        self.assertIsNone(handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example/x"))


class SecretTest(unittest.TestCase):
    KEY = "k3y-VALUE-do-not-leak"
    TOKEN = "tok3n/VALUE+secret"
    EU = "https://eu.example.org/list/content?token="

    def test_header_not_in_meta(self):
        rec = Recorder(FakeResponse(b"{}"))
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f.json", opener=rec, headers={"Ocp-Apim-Subscription-Key": self.KEY})
            meta_text = (tmp / "f.json.meta.json").read_text(encoding="utf-8")
        self.assertNotIn(self.KEY, meta_text)
        self.assertEqual(rec.requests[0].get_header("Ocp-apim-subscription-key"), self.KEY)  # but it was sent

    def test_header_not_in_errors(self):
        for answer in (urllib.error.URLError("boom " + self.KEY), FakeResponse(status=500), FakeResponse(b"")):
            with temp_dir() as tmp:
                with self.assertRaises(fetch.FetchError) as cm:
                    fetch.download(URL, tmp / "f", opener=Recorder(answer), headers={"X-Key": self.KEY})
                self.assertNotIn(self.KEY, str(cm.exception))

    def test_header_not_sent_to_another_host(self):
        rec = Recorder(redirect("https://files.example.org/s"), FakeResponse(b"d", url="https://files.example.org/s"))
        with temp_dir() as tmp:
            fetch.download(URL, tmp / "f", opener=rec, headers={"X-Key": self.KEY}, redirect_hosts=("files.example.org",))
        self.assertIsNone(rec.requests[1].get_header("X-key"))
        self.assertEqual(rec.requests[0].get_header("X-key"), self.KEY)

    def test_secret_param_redacted(self):
        url = self.EU + urllib.parse.quote(self.TOKEN, safe="")
        raw_url = self.EU + self.TOKEN
        for target in (url, raw_url):
            with temp_dir() as tmp:  # success: meta
                fetch.download(target, tmp / "f.xml", opener=Recorder(FakeResponse(b"<x/>", url=target)),
                               secret_params=("token",))
                meta_text = (tmp / "f.xml.meta.json").read_text(encoding="utf-8")
                self.assertNotIn(self.TOKEN, meta_text)
                self.assertNotIn(urllib.parse.quote(self.TOKEN, safe=""), meta_text)
                self.assertIn("token=***", json.loads(meta_text)["url"])
            for answer in (urllib.error.URLError("failed for " + target), FakeResponse(status=403, url=target)):
                with temp_dir() as tmp:  # failed fetch: message
                    with self.assertRaises(fetch.FetchError) as cm:
                        fetch.download(target, tmp / "f.xml", opener=Recorder(answer), secret_params=("token",))
                    self.assertNotIn(self.TOKEN, str(cm.exception))
                    self.assertNotIn(urllib.parse.quote(self.TOKEN, safe=""), str(cm.exception))
            with temp_dir() as tmp:  # refused redirect (the Location carries the token too)
                rec = Recorder(redirect("https://evil.example/x?token=" + self.TOKEN), FakeResponse(b"d"))
                with self.assertRaises(fetch.FetchError) as cm:
                    fetch.download(target, tmp / "f.xml", opener=rec, secret_params=("token",))
                self.assertNotIn(self.TOKEN, str(cm.exception))
                self.assertEqual(len(rec.requests), 1)

    def test_no_chained_exception_holds_the_secret(self):
        target = self.EU + self.TOKEN
        errors = [urllib.error.URLError("failed for " + target),
                  urllib.error.HTTPError(target, 403, "Forbidden", {}, None),
                  OSError("reset " + target)]
        for answer in errors:
            with temp_dir() as tmp:
                with self.assertRaises(fetch.FetchError) as cm:
                    fetch.download(target, tmp / "f", opener=Recorder(answer), secret_params=("token",))
                exc = cm.exception
                self.assertIsNone(exc.__cause__)
                self.assertIsNone(exc.__context__)
                self.assertNotIn(self.TOKEN, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))

    def test_refusal_of_plain_http_hides_token(self):
        with temp_dir() as tmp:
            with self.assertRaises(fetch.FetchError) as cm:
                fetch.download("http://x.example/c?token=" + self.TOKEN, tmp / "f", opener=Recorder(), secret_params=("token",))
            self.assertNotIn(self.TOKEN, str(cm.exception))


class RedactorFormsTest(unittest.TestCase):
    """Final review, Important 1: the escaped forms of a secret are redacted too, and the text of an exception raised
    while the request is built or sent never reaches the message."""
    KEY = "0123456789abcdef\nfedcba9876543210"

    def test_repr_escaped_and_quoted_forms(self):
        red = fetch._Redactor("https://x.example/a", (), {"K": self.KEY})
        for text in ("Invalid header value b'%s'" % repr(self.KEY.encode())[2:-1],
                     "value %s" % repr(self.KEY)[1:-1],
                     urllib.parse.quote_plus(self.KEY), urllib.parse.quote(self.KEY, safe="")):
            got = red.text(text)
            self.assertNotIn("0123456789abcdef", got, text)
            self.assertNotIn("fedcba9876543210", got, text)

    def test_exception_text_never_in_message(self):
        leaky = ["Invalid header value b'0123456789abcdef\\nfedcba9876543210'",
                 "something odd 0123456789abcdef"]
        for exc in (ValueError(leaky[0]), urllib.error.URLError(leaky[1]), OSError(leaky[1]), TypeError(leaky[1])):
            with temp_dir() as tmp:
                with self.assertRaises(fetch.FetchError) as cm:
                    fetch.download(URL, tmp / "f", opener=opener_for(exc=exc), headers={"X-Key": "zzz"})
                msg = str(cm.exception)
                self.assertNotIn("0123456789abcdef", msg)
                self.assertNotIn("something odd", msg)
                self.assertIn(type(exc).__name__, msg)


class BuildUrlTest(unittest.TestCase):
    def test_build_url_encodes(self):
        url = fetch.build_url("gleif", name="Acme & Sons / Ltd", country="TR")
        self.assertIn("Acme%20%26%20Sons%20%2F%20Ltd", url)
        self.assertNotIn("Acme &", url)
        self.assertTrue(url.startswith("https://api.gleif.org/"))

    def test_build_url_unknown_source(self):
        with self.assertRaises(ValueError):
            fetch.build_url("nope")

    def test_build_url_missing_param(self):
        with self.assertRaises(ValueError):
            fetch.build_url("gleif", name="x")

    def test_build_url_no_params(self):
        self.assertEqual(fetch.build_url("tcmb"), "https://www.tcmb.gov.tr/kurlar/today.xml")

    def test_comtrade_totals_only_and_key_header(self):
        url = fetch.build_url("comtrade_preview", reporter="792", partner="860", cmd="0713", period="2023", flow="M")
        for part in ("partner2Code=0", "motCode=0", "customsCode=C00", "reporterCode=792", "cmdCode=0713"):
            self.assertIn(part, url)
        self.assertEqual(fetch.source("comtrade_keyed")["key_header"], "Ocp-Apim-Subscription-Key")
        self.assertNotIn("subscription-key", fetch.build_url("comtrade_keyed", reporter="792", partner="860",
                                                              cmd="0713", period="2023", flow="M"))

    def test_new_sources_complete(self):
        names = ("comtrade_preview", "comtrade_keyed", "wits", "gleif", "un", "ofac_sdn", "ofac_cons", "eu", "uk")
        for name in names:
            info = fetch.source(name)
            self.assertTrue(info["url"].startswith("https://"), name)
            self.assertIsInstance(info["max_bytes"], int)
            self.assertEqual(info["redirect_hosts"], [], name)
            self.assertTrue(info["credit"])
            self.assertIn(info["format"], ("json", "xml", "zip", "csv"))
        self.assertEqual(fetch.source("eu")["secret_params"], ["token"])
        self.assertEqual(fetch.source("comtrade_preview")["max_bytes"], 5 * 1024 * 1024)
        self.assertEqual(fetch.source("uk")["max_bytes"], 100 * 1024 * 1024)
        self.assertNotIn("token", fetch.source("comtrade_keyed"))  # no key value in sources.json


if __name__ == "__main__":
    unittest.main()
