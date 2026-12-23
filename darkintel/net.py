"""Bounded HTTPS requests to public archives and registries. Redirects are manual."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import http.client
import ssl
import time
from functools import wraps
from urllib.parse import urlsplit

from . import VERSION

UA = f"DarkIntel/{VERSION} (claim replication research)"
MAX_BYTES = 8 * 1024 * 1024


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass
class Receipt:
    url: str
    method: str = "GET"
    status: int = 0
    fetched: str = ""
    body: bytes = b""
    sha256: str = ""
    error: str = ""
    via: str = "direct"
    headers: dict = field(default_factory=dict)
    elapsed: float = 0.0

    @property
    def ok(self):
        return self.status == 200 and not self.error

    def text(self):
        return self.body.decode("utf-8", "replace")


HOSTS = frozenset({
    "standards-oui.ieee.org", "web.archive.org", "index.commoncrawl.org", "data.commoncrawl.org",
    "rdap.org", "rdap.arin.net", "rdap.db.ripe.net", "rdap.apnic.net", "rdap.lacnic.net", "rdap.afrinic.net",
})


def fetch(url, *, headers=None, timeout=40, max_bytes=MAX_BYTES):
    u = urlsplit(url)
    r = Receipt(url=url)
    if u.scheme != "https" or u.netloc not in HOSTS or u.fragment:
        r.error = "Unexpected destination."
        r.fetched = now()
        return r
    h = {"User-Agent": UA, "Accept-Encoding": "identity", "Accept": "*/*"}
    h.update(headers or {})
    conn = http.client.HTTPSConnection(u.hostname, timeout=timeout, context=ssl.create_default_context())
    start = time.monotonic()
    try:
        conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""), headers=h)
        res = conn.getresponse()
        r.status = res.status
        r.headers = {k.lower(): v for k, v in res.getheaders() if k.lower() in (
            "content-type", "content-range", "location", "date", "retry-after", "last-modified")}
        data = bytearray()
        while True:
            chunk = res.read1(65536)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > max_bytes:
                r.error = "Response exceeded the size limit."
                break
        r.body = bytes(data)
        if res.length and not r.error:
            r.error = "Response ended before the declared content length."
    except ssl.SSLError as err:
        r.error = f"TLS failed: {err.reason or err}"
    except (OSError, http.client.HTTPException, ValueError) as err:
        r.error = f"{type(err).__name__}: {err}"[:300]
    finally:
        conn.close()
    r.elapsed = round(time.monotonic() - start, 2)
    r.fetched = now()
    r.sha256 = hashlib.sha256(r.body).hexdigest() if r.body else ""
    if not r.error and r.status == 429:
        r.error = "Rate limited by the source."
    return r


def direct_only(fn):
    """Never silently fall back to a direct request."""
    @wraps(fn)
    def guarded(job, cfg):
        if cfg.get("tor"):
            return [Receipt(url=job.url, via="blocked", fetched=now(), error="Selected route unsupported. No request sent.")]
        return fn(job, cfg)
    return guarded
