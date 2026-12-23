import csv
import io

from .. import net
from .common import Job

NAME, LABEL, SOURCE_CLASS = "bssid", "IEEE prefix registry", "wifi"
OUI = "https://standards-oui.ieee.org/oui/oui.csv"


def requires(cfg):
    return ""


def plan(case, cfg):
    jobs = []
    macs = [i for i in case.searchable(local=True) if i.kind in ("mac", "oui")]
    if macs:
        jobs.append(Job(NAME, macs[0].key, OUI, "IEEE registry download (no MAC sent)", extra=dict(oui=[m.key for m in macs], sends=False)))
    return jobs


@net.direct_only
def run(job, cfg):
    return [net.fetch(job.url, headers={"Accept": "text/csv"}, timeout=90, max_bytes=16 * 1024 * 1024)]


def analyze(job, receipts, case):
    r = receipts[0]
    keys = job.extra["oui"]
    def fail(reason):
        return [dict(target=k, verdict="error", summary=reason, detail={}) for k in keys]
    if not r.ok:
        return fail(r.error or f"IEEE HTTP {r.status}")
    try:
        reg = {row["Assignment"].upper(): row["Organization Name"]
               for row in csv.DictReader(io.StringIO(r.text().lstrip("\ufeff")), strict=True)}
    except (csv.Error, KeyError, TypeError, AttributeError):
        return fail("Invalid IEEE registry.")
    if not reg:
        return fail("Empty IEEE registry.")
    out = []
    for key in keys:
        prefix = key[4:10].upper()
        holder = reg.get(prefix)
        if int(prefix[:2], 16) & 3:
            out.append(dict(target=key, verdict="info", summary="Group or local address. Assignment uncertain.", detail={}))
        elif holder:
            out.append(dict(target=key, verdict="reference", summary=f"IEEE lists {prefix} under {holder}.",
                            detail=dict(scope="prefix", prefix=prefix, holder=holder, period="current")))
        else:
            out.append(dict(target=key, verdict="not_found", summary=f"No {prefix} entry in this MA-L response.", detail={}))
    return out
