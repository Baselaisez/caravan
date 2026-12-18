"""The only module that touches the network: one HTTPS download, size-capped and checked."""
from __future__ import annotations

import hashlib
import http.client
import os
import re
import string
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Iterable, Optional
from urllib.parse import parse_qsl, quote, quote_plus, urljoin, urlparse

from . import io_utf8

FETCHES = "fetches"  # the one folder under caravan-data where downloads and manual saves go
MAX_BYTES = 5 * 1024 * 1024
CHUNK = 64 * 1024
MAX_HOPS = 3
_SOURCES = Path(__file__).parent / "data" / "sources.json"
_REDIRECTS = (301, 302, 303, 307, 308)


class FetchError(Exception):
    """The download failed; the message says why."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Hand a 3xx back to ``download``, which checks the target before any second request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def source(name: str) -> dict:
    """The ``data/sources.json`` entry called ``name``; an unknown name is a ValueError."""
    sources = io_utf8.read_json(_SOURCES)
    if name not in sources:
        raise ValueError("unknown source %r (one of %s)" % (name, ", ".join(sources)))
    return sources[name]


def build_url(source_name: str, **params) -> str:
    """Fill the source's ``url`` template, URL-encoding every parameter. A missing parameter is a ValueError."""
    template = source(source_name)["url"]
    names = {f for _, f, _, _ in string.Formatter().parse(template) if f}
    missing = sorted(names - set(params))
    if missing:
        raise ValueError("source %r needs the parameter(s) %s" % (source_name, ", ".join(missing)))
    return template.format(**{n: quote(str(params[n]), safe="") for n in names})


def _arm_timeout(resp, seconds: float) -> None:
    """Best effort: make the next socket wait at most ``seconds``, so a slow sender cannot hold one read for long."""
    try:
        resp.fp.raw._sock.settimeout(seconds)
    except Exception:
        pass


def _secret_values(url: str, secret_params: Iterable[str], headers: Dict[str, str]) -> list:
    values = []
    wanted = set(secret_params)
    for key, value in parse_qsl(urlparse(url).query, keep_blank_values=True):
        if key in wanted and value:
            values.append(value)
    for name in wanted:  # a token that carries "+" or "%" is not always parsed back to the same text
        m = re.search(r"(?:^|[?&])%s=([^&#]*)" % re.escape(name), url)
        if m and m.group(1):
            values.append(m.group(1))
    values.extend(v for k, v in headers.items() if v and k.lower() != "user-agent")
    out = set()
    for v in values:
        forms = {v, quote(v, safe=""), quote(v), quote_plus(v, safe=""), repr(v)[1:-1],
                 repr(v.encode("utf-8"))[2:-1]}
        # each run of a value between whitespace or control characters (the primary and the secondary key of a
        # two-line key file) is redacted on its own as well, when it is long enough not to be a common word
        forms.update(part for part in re.split(r"[\s\x00-\x1f\x7f]+|\\[nrt]", v) if len(part) >= 8)
        out.update(f for f in forms if f)
    return sorted(out, key=len, reverse=True)


def _redact_url(url: str, secret_params: Iterable[str]) -> str:
    for name in secret_params:
        url = re.sub(r"((?:^|[?&])%s=)[^&#]*" % re.escape(name), r"\1***", url)
    return url


class _Redactor:
    def __init__(self, url, secret_params, headers):
        self.url, self.params = url, tuple(secret_params)
        self.values = _secret_values(url, self.params, headers)

    def text(self, text) -> str:
        text = str(text)
        for v in self.values:
            text = text.replace(v, "***")
        return _redact_url(text, self.params)


def _failure_text(exc: BaseException) -> str:
    """A fixed message for an exception raised while the request was built, sent or read. It names the exception's
    type (and the operating-system error number) but never carries its text, which can hold a header value or the
    URL with a token in it (http.client puts the bad header value in its ValueError)."""
    reason = getattr(exc, "reason", None) if isinstance(exc, urllib.error.URLError) else None
    names = [type(exc).__name__]
    if isinstance(reason, BaseException):
        names.append(type(reason).__name__)
    errno = next((e.errno for e in (exc, reason) if isinstance(e, OSError) and isinstance(e.errno, int)), None)
    return "the request could not be sent or its answer read (%s%s); the details are not shown because they can " \
           "carry a key or token" % (", ".join(names), ", error %d" % errno if errno is not None else "")


def download(url: str, dest: Path, timeout: int = 20, opener: Optional[Callable] = None, max_bytes: int = MAX_BYTES,
             headers: Optional[Dict[str, str]] = None, redirect_hosts: Iterable[str] = (), deadline: float = 120,
             secret_params: Iterable[str] = ()) -> Path:
    """Fetch ``url`` (https only, TLS verified) into ``dest`` and write ``<dest>.meta.json`` beside it.

    The body is streamed to a temporary file in 64 KB chunks and stops at ``max_bytes``. ``deadline`` is the total
    seconds for the whole download. Redirects are followed by hand, up to 3 hops, only to https on the asked host or
    on a host in ``redirect_hosts``, and each target is checked before it is requested. Header values and the values
    of ``secret_params`` in the URL appear in no meta file and no error message."""
    dest = Path(dest)
    sent = dict(headers or {})
    red = _Redactor(url, secret_params, sent)
    asked = urlparse(url)
    if asked.scheme != "https" or not asked.hostname:
        raise FetchError("only https URLs are fetched, got %r" % red.text(url))
    asked_host = asked.hostname.lower()
    allowed = {asked_host} | {h.lower() for h in redirect_hosts}
    open_url = opener or urllib.request.build_opener(_NoRedirect).open
    started = time.monotonic()

    def left() -> float:
        remaining = deadline - (time.monotonic() - started)
        if remaining <= 0:
            raise FetchError("the download did not finish within the deadline of %s seconds" % deadline)
        return remaining

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=dest.name + ".", suffix=".tmp")
    try:
        digest, size = hashlib.sha256(), 0
        current = url
        with os.fdopen(fd, "wb") as out:
            for hop in range(MAX_HOPS + 1):
                req_headers = {"User-Agent": "caravan-fx"}
                if urlparse(current).hostname.lower() == asked_host:
                    req_headers.update(sent)  # a key is never sent to another host
                request = urllib.request.Request(current, headers=req_headers)
                location, status, failure = None, None, None
                try:
                    with open_url(request, timeout=min(timeout, left())) as resp:
                        status = getattr(resp, "status", None)
                        if status in _REDIRECTS:
                            location = (getattr(resp, "headers", None) or {}).get("Location") or None
                        elif status == 200:
                            final = urlparse(resp.geturl())
                            if final.scheme != "https" or (final.hostname or "").lower() not in allowed:
                                raise FetchError("the request was redirected to %s://%s, which is not https on an allowed host"
                                                 % (final.scheme, final.hostname))
                            read = getattr(resp, "read1", None) or resp.read  # read1 returns what has arrived
                            while True:
                                _arm_timeout(resp, min(timeout, left()))
                                chunk = read(CHUNK)
                                if not chunk:
                                    break
                                size += len(chunk)
                                if size > max_bytes:
                                    raise FetchError("the file is larger than %d bytes" % max_bytes)
                                digest.update(chunk)
                                out.write(chunk)
                                left()
                        else:
                            raise FetchError("the server answered status %s" % status)
                except urllib.error.HTTPError as exc:
                    status, location = exc.code, (exc.headers or {}).get("Location") or None
                    if exc.fp is not None:  # Python 3.9: close() on an HTTPError without a body raises KeyError
                        exc.close()
                    if status not in _REDIRECTS:
                        failure = FetchError("the server answered status %s" % status)
                except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, TypeError) as exc:
                    failure = FetchError(_failure_text(exc))
                if failure is not None:
                    raise failure  # raised outside the except block, so no original exception (with the URL) is chained
                if location is None and status in _REDIRECTS:
                    raise FetchError("the server redirected without saying where")
                if location is None:
                    break
                target = urlparse(urljoin(current, location))
                if target.scheme != "https" or (target.hostname or "").lower() not in allowed:
                    raise FetchError("the server redirected to %s://%s, which is not https on an allowed host; the file "
                                     "is not fetched from there. Download it in a browser and import the saved file "
                                     "instead" % (target.scheme, target.hostname))
                if hop == MAX_HOPS:
                    raise FetchError("the server redirected more than %d times" % MAX_HOPS)
                current = urljoin(current, location)
        if size == 0:
            raise FetchError("the server sent an empty body")
        meta = {"url": red.text(url), "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": digest.hexdigest(), "bytes": size}
        os.replace(tmp, dest)
        tmp = None
        io_utf8.atomic_write_json(dest.with_name(dest.name + ".meta.json"), meta)
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return dest
