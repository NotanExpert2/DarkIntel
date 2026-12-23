"""Compare claimed site URLs with the Wayback Machine capture index."""
import json
from datetime import datetime, timezone
from urllib.parse import urlencode

from .. import model, net
from .common import Job, ident

NAME, LABEL, SOURCE_CLASS = "archive", "Internet Archive / Wayback", "archive"
PAGE = 2000        # rows per CDX request
MAX_PAGES = 10     # follow resume keys up to PAGE * MAX_PAGES rows, then report the result as incomplete


def requires(cfg):
    return ""


def plan(case, cfg):
    jobs = []
    years = [t.astimezone(timezone.utc).year for event in case.events for t in (event.start, event.end)]
    if case.meta.get("incident_time"):
        years.append(model._dt(case.meta["incident_time"], case.tz, "incident").astimezone(timezone.utc).year)
    span = {"from": min(years), "to": max(years)} if years else {}
    for i in case.searchable():
        if i.kind == "url":
            q = urlencode(dict(url=i.key.partition(":")[2], output="json", fl="timestamp,original,statuscode,digest",
                               filter="statuscode:200", limit=PAGE, showResumeKey="true", **span))
            jobs.append(Job(NAME, i.key, "https://web.archive.org/cdx/search/cdx?" + q,
                            f"Wayback index for requested URL (follows resume keys, up to {MAX_PAGES} pages)", extra=span))
    return jobs


def split_page(data):
    """CDX JSON with showResumeKey ends with an empty row and a one-item resume row."""
    if len(data) >= 2 and data[-2] == [] and isinstance(data[-1], list) and len(data[-1]) == 1:
        return data[:-2], str(data[-1][0])
    return data, ""


@net.direct_only
def run(job, cfg):
    out = [net.fetch(job.url, headers={"Accept": "application/json"}, timeout=60)]
    while len(out) < MAX_PAGES:
        try:
            _, key = split_page(json.loads(out[-1].body)) if out[-1].ok else ([], "")
        except (ValueError, KeyError, TypeError):
            break
        if not key:
            break
        out.append(net.fetch(job.url + "&" + urlencode(dict(resumeKey=key)), headers={"Accept": "application/json"}, timeout=60))
    return out


def analyze(job, receipts, case):
    for page in receipts:
        if not page.ok:
            return [dict(verdict="error", summary=f"{LABEL}: {page.error or 'HTTP %s' % page.status}", detail={})]
    def error():
        return [dict(verdict="error", summary="Unrecognized archive response.", detail={})]
    rows, resume = [], ""
    for n, page in enumerate(receipts):
        try:
            data = json.loads(page.body)
        except ValueError:
            return error()
        if not isinstance(data, list):
            return error()
        data, resume = split_page(data)
        if data and isinstance(data[0], list) and data[0] == ["timestamp", "original", "statuscode", "digest"][:len(data[0])]:
            data = data[1:]
        elif n == 0 and data:
            return error()
        rows.extend(data)
    truncated = bool(resume)
    i = ident(case, job.target)
    requested = job.target.partition(":")[2]
    caps = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 3 or not isinstance(row[1], str):
            return error()
        try:
            stamp = datetime.strptime(row[0], "%Y%m%d%H%M%S")
            original = model.norm("url", row[1])
        except (ValueError, TypeError):
            return error()
        if (str(row[2]) == "200" and original == requested and not any(c in row[1] for c in "?#")
                and job.extra.get("from", 1) <= stamp.year <= job.extra.get("to", 9999)):
            caps.append(dict(timestamp=row[0], url=row[1], status="200", digest=row[3] if len(row) > 3 else ""))
    cover = dict(pages=len(receipts), rows_returned=len(rows), truncated=truncated,
                 first_row=min((r[0] for r in rows), default=""), last_row=max((r[0] for r in rows), default=""))
    if caps:
        caps.sort(key=lambda row: row["timestamp"])
        span = f"{caps[0]['timestamp'][:8]} to {caps[-1]['timestamp'][:8]}"
        more = (f" INCOMPLETE: the index has more rows after {cover['last_row'][:8]}; "
                f"stopped after {len(receipts)} page(s).") if truncated else ""
        return [dict(verdict="reference",
                     summary=f"Wayback lists {len(caps)} matching HTTP 200 captures for {i.value}, {span}.{more}",
                     detail=dict(scope="archive", captures=caps, period="archive", coverage=cover, incomplete=truncated,
                                 note="A crawler timestamp cannot establish a client visit."))]
    if truncated:
        return [dict(verdict="error", summary=f"No matching captures for {i.value} in {len(rows)} rows, "
                     "but the index has more rows than were read.", detail=dict(coverage=cover))]
    return [dict(verdict="not_found", summary=f"No matching successful captures for {i.value} in the returned rows.",
                 detail=dict(coverage=cover))]
