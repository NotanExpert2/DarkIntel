"""Compare an explicitly selected public home page with one archived crawl.
The archive is the only destination. Raw web pages are never rendered.
"""
import base64
from datetime import datetime, timezone
import gzip
import hashlib
import io
import ipaddress
import json
import re
import time
from urllib.parse import urlencode
import zlib

from .. import net
from .common import Job

NAME, LABEL, SOURCE_CLASS = "crawl", "Common Crawl", "archive"
MAX_RECORD = 4 * 1024 * 1024
MAX_ROWS = 4
BAD = (ValueError, TypeError, KeyError, AttributeError, EOFError, OverflowError,
       gzip.BadGzipFile, zlib.error)


def requires(cfg):
    return ""


def require(test, why):
    if not test:
        raise ValueError(why)


def plan(case, cfg):
    jobs = []
    for item in case.searchable():
        if item.kind != "url" or "collection" not in item.attrs:
            continue
        name = item.attrs["collection"]
        require(isinstance(name, str) and re.fullmatch(r"CC-MAIN-20[0-9]{2}-[0-9]{2}", name),
                "Use an archive collection ID such as CC-MAIN-2023-50.")
        site = item.key.partition(":")[2]
        expected = item.attrs.get("reported_ip")
        if expected is not None:
            require(isinstance(expected, str) and "%" not in expected, "Invalid reported_ip")
            expected = str(ipaddress.ip_address(expected))
        query = urlencode(dict(url=site, matchType="exact", output="json"))
        jobs.append(Job(NAME, item.key, f"https://index.commoncrawl.org/{name}-index?{query}",
                        f"Index and up to {MAX_ROWS} archived responses from data.commoncrawl.org",
                        extra=dict(collection=name, site=site, expected=expected)))
    return jobs


def ref(row, crawl):
    allowed = "warc|crawldiagnostics"
    filename = row["filename"]
    require(re.fullmatch(r"crawl-data/" + re.escape(crawl) +
                         r"/segments/[0-9.]+/(?:" + allowed + r")/[A-Za-z0-9_.-]+\.warc\.gz", filename)
            and ".." not in filename, "Unexpected archive path")
    offset, length = int(row["offset"]), int(row["length"])
    require(0 <= offset < 2**44 and 0 < length <= MAX_RECORD, "Invalid or oversized byte range")
    return "https://data.commoncrawl.org/" + filename, [offset, offset + length - 1]


def parse_record(data, row, requested):
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        payload = f.read(8 * 1024 * 1024 + 1)
    require(len(payload) <= 8 * 1024 * 1024, "Oversize WARC")
    head, sep, block = payload.partition(b"\r\n\r\n")
    lines = head.splitlines()
    require(sep and lines and lines[0] in (b"WARC/1.0", b"WARC/1.1"), "Invalid WARC header")
    fields = {}
    for line in lines[1:]:
        name, sep, val = line.partition(b":")
        key = name.decode("ascii").lower()
        require(sep and (key not in fields or key not in {
            "warc-ip-address", "warc-date", "warc-target-uri", "warc-type",
            "warc-record-id", "content-length", "warc-block-digest", "warc-payload-digest"}), "Invalid or ambiguous WARC fields")
        fields[key] = val.strip().decode("utf-8", "replace")
    require(fields["warc-type"] == "response", "Not an original response record")
    uri = fields["warc-target-uri"]
    if uri.startswith("<") and uri.endswith(">"):
        uri = uri[1:-1]
    require(uri == row["url"] and uri in {requested, requested.removesuffix("/")}, "WARC and index URL disagree")
    stamp = datetime.fromisoformat(fields["warc-date"].replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "WARC date lacks UTC offset")
    stamp = stamp.astimezone(timezone.utc)
    require(stamp.strftime("%Y%m%d%H%M%S") == row["timestamp"], "WARC and index date disagree or out of scope")
    size = int(fields["content-length"])
    require(size > 0 and len(block) >= size and not block[size:].strip(), "WARC length mismatch")
    # Common Crawl uses base32 SHA-1 as a WARC checksum. Local manifests use SHA-256.
    check = fields.get("warc-block-digest", "")
    if check.lower().startswith("sha1:"):
        actual = base64.b32encode(hashlib.sha1(block[:size], usedforsecurity=False).digest()).decode()
        require(actual == check[5:].upper(), "WARC block checksum mismatch")
    if row.get("digest") and fields.get("warc-payload-digest"):
        require("sha1:" + row["digest"].lower() == fields["warc-payload-digest"].lower(),
                "Index and WARC payload digests differ")
    status = re.match(rb"HTTP/[0-9.]+ ([0-9]{3})\b", block[:size])
    require(status and status[1].decode() == str(row["status"]), "HTTP status mismatch")
    require("%" not in fields["warc-ip-address"], "Unexpected IP scope")
    ip = str(ipaddress.ip_address(fields["warc-ip-address"]))
    return dict(url=uri, utc=stamp.isoformat(), ip=ip, http_status=int(status[1]),
                record_id=fields["warc-record-id"])


def records(job, index):
    if index.status == 404 and not index.error:
        msg = json.loads(index.body).get("message", "")
        if isinstance(msg, str) and msg.lower().startswith("no captures found"):
            return []
    require(index.ok and index.body.strip(), index.error or f"Index HTTP {index.status} or empty body")
    rows = [json.loads(line) for line in index.body.splitlines() if line.strip()]
    site = job.extra["site"]
    return [row for row in rows if row["url"] in {site, site.removesuffix("/")} and row.get("mime") != "warc/revisit"]


@net.direct_only
def run(job, cfg):
    time.sleep(3)
    index = net.fetch(job.url, max_bytes=1024 * 1024)
    result = [index]
    try:
        for row in records(job, index)[:MAX_ROWS]:
            address, (start, end) = ref(row, job.extra["collection"])
            time.sleep(1)
            result.append(net.fetch(address, headers={"Range": f"bytes={start}-{end}"}, max_bytes=MAX_RECORD))
            if result[-1].status in (401, 403, 429, 503):
                break
    except BAD:
        pass  # analyze() repeats the same checks and records any failure
    return result


def analyze(job, receipts, case):
    captures, errors = [], []
    try:
        rows = records(job, receipts[0])
        if len(rows) > MAX_ROWS:
            errors.append(f"Sample limited to {MAX_ROWS} of {len(rows)} eligible captures.")
        if len(receipts) != 1 + min(len(rows), MAX_ROWS):
            errors.append("Some archive records could not be retrieved.")
        for row, receipt in zip(rows[:MAX_ROWS], receipts[1:]):
            try:
                address, (start, end) = ref(row, job.extra["collection"])
                cr = re.fullmatch(fr"bytes {start}-{end}/([0-9]+)", receipt.headers.get("content-range", ""))
                require(receipt.url == address and not receipt.error and receipt.status == 206 and cr
                        and int(cr[1]) > end and len(receipt.body) == end - start + 1,
                        receipt.error or f"Invalid archive range or HTTP {receipt.status}")
                captures.append(parse_record(receipt.body, row, job.extra["site"]))
            except BAD as err:
                errors.append(str(err)[:160])
    except BAD as err:
        errors.append(str(err)[:160])
    expected = job.extra["expected"]
    detail = dict(scope="crawler_only", collection=job.extra["collection"], captures=captures,
                  expected_ip=expected, incomplete=bool(errors), errors=errors)
    if captures:
        verdict = "reference"
        summary = f"{len(captures)} archived response(s)."
        if expected:
            same = sum(c["ip"] == expected for c in captures)
            detail["same_ip_count"] = same
            summary += f" {same} show the reported server IP."
        summary += " These are observations by a crawler."
    elif errors:
        verdict, summary = "error", "Archive check incomplete. See the saved errors."
    else:
        verdict, summary = "not_found", "No eligible captures in the returned index."
    return [dict(verdict=verdict, summary=summary, detail=detail)]
