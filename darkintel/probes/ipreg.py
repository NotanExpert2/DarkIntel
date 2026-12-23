"""IP registration (RDAP) for IP addresses claimed as digital markers."""
import json
from ipaddress import ip_address

from .. import net
from .common import Job, ident

NAME, LABEL, SOURCE_CLASS = "ipreg", "IP registration (RDAP)", "registry"
RIRS = ("rdap.arin.net", "rdap.db.ripe.net", "rdap.apnic.net", "rdap.lacnic.net", "rdap.afrinic.net")


def requires(cfg):
    return ""


def plan(case, cfg):
    base = "https://rdap.arin.net/registry/ip/" if cfg.get("arin_only") else "https://rdap.org/ip/"
    return [Job(NAME, i.key, base + i.key.partition(":")[2], "IP range record")
            for i in case.searchable() if i.kind == "ip"]


@net.direct_only
def run(job, cfg):
    r = net.fetch(job.url, headers={"Accept": "application/rdap+json"})
    out = [r]
    loc = r.headers.get("location", "")
    if (not cfg.get("arin_only") and r.status in (301, 302, 303, 307, 308)
            and loc.startswith("https://") and loc.split("/")[2] in RIRS
            and loc.endswith("/ip/" + job.target.partition(":")[2]) and "?" not in loc and "#" not in loc):
        out.append(net.fetch(loc, headers={"Accept": "application/rdap+json"}))
    return out


def analyze(job, receipts, case):
    i = ident(case, job.target)
    r = receipts[-1]
    if not r.ok:
        return [dict(verdict="error", summary=f"RDAP: {r.error or 'HTTP %s' % r.status}", detail={})]
    try:
        d = json.loads(r.body)
    except ValueError:
        return [dict(verdict="error", summary="RDAP: unreadable response", detail={})]
    try:
        if d.get("errorCode") or not ip_address(d["startAddress"]) <= ip_address(i.value) <= ip_address(d["endAddress"]):
            raise ValueError()
    except (AttributeError, KeyError, TypeError, ValueError):
        return [dict(verdict="error", summary="RDAP returned no valid covering range.", detail={})]
    names = []
    for e in d.get("entities", []):
        if "registrant" not in e.get("roles", []):
            continue
        for row in e.get("vcardArray", [None, []])[1]:
            if len(row) >= 4 and row[0] == "fn" and isinstance(row[3], str):
                names.append(row[3])
    def event(rows, action):
        return next((e.get("eventDate") for e in rows or [] if e.get("eventAction") == action), None)
    registered, changed = event(d.get("events"), "registration"), event(d.get("events"), "last changed")
    network = d.get("name") or d.get("handle", "")
    detail = dict(scope="network", network=network, handle=d.get("handle", ""), start=d["startAddress"], end=d["endAddress"],
                  holder=", ".join(names), registered=registered, last_changed=changed, period="current",
                  note="This is today's record. A record changed after the period of interest may not show who held "
                       "the range then. Consult the registry's historical records.")
    label = detail["holder"] or network or "unnamed range"
    dates = "".join([f" Registered {registered[:10]}." if registered else "",
                     f" Last changed {changed[:10]}." if changed else ""])
    return [dict(verdict="reference", summary=f"RDAP places {i.value} in {detail['start']} – {detail['end']} ({label}).{dates}",
                 detail=detail)]
