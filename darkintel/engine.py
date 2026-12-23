"""Plan, run and judge a replication."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
import hashlib
import re
import json

from . import VERSION, net, store
from .probes import ALL, BY_NAME

VERDICTS = {
    "echo": "Already supplied",
    "reference": "Reference located",
    "consistent": "Label matches reference",
    "review": "Review label difference",
    "no_match": "No match in the returned records",
    "inconclusive": "Incomplete source coverage",
    "not_tested": "Untested",
    "unverified": "No event record supplied",
}
LOCATION_EVENT_NOTE = (
    "Each total covers a window. A dated post, crawler capture, registry entry or index date cannot "
    "link a client to an access point. Check the original event records for a client, access point, "
    "attempt or connection, timestamp with offset, and a documented link to a profile. "
    "Even device activity alone cannot establish who was present.")


def config_from_env(env, args=None):
    return {"tor": bool(env.get("DARKINTEL_TOR"))}


def plan(case, cfg, only=None):
    probes, skipped, jobs = [], {}, []
    only = {"bssid"} if only is None else set(only)
    unknown = only - set(BY_NAME)
    if unknown:
        raise ValueError(f"Unknown source(s) {sorted(unknown)}")
    for p in ALL:
        if p.NAME not in only:
            continue
        if cfg.get("tor"):
            skipped[p.NAME] = "Requested route is unsupported. No direct fallback."
            continue
        why = p.requires(cfg)
        if why:
            skipped[p.NAME] = why
            continue
        probes.append(p.NAME)
        jobs += p.plan(case, cfg)
    public = [j.public() for j in jobs]
    spec = dict(case=case.sha256, jobs=public, probes=probes, skipped=skipped,
                route="blocked" if cfg.get("tor") else "direct")
    sha = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    return dict(jobs=jobs, public=public, probes=probes, skipped=skipped, sha256=sha,
                case_sha256=case.sha256, selected=sorted(only))


def outbound(case, p):
    """Which identifiers leave the machine, and to whom."""
    by = {}
    for j in p["jobs"]:
        if j.extra.get("sends") is False:
            continue
        host = j.url.split("/")[2]
        if j.probe == "ipreg" and host == "rdap.org":
            host += " and a possible regional registry referral"
        by.setdefault(j.target, set()).add(host)
    return {k: sorted(v) for k, v in by.items()}


def execute(db, case, p, cfg, progress=print):
    if p["case_sha256"] != case.sha256:
        raise ValueError("Plan belongs to a different case.")
    expected = plan(case, cfg, p["selected"])
    if p["sha256"] != expected["sha256"] or p["jobs"] != expected["jobs"]:
        raise ValueError("The request plan changed. Review a new plan.")
    p = expected
    route = "blocked" if cfg.get("tor") else "direct"
    run_id = store.new_run(db, case, p["sha256"], p["probes"], route, VERSION, net.now())
    groups = {}
    for j in p["jobs"]:
        groups.setdefault(j.probe, []).append(j)

    def work(name):
        mod = BY_NAME[name]
        for j in groups[name]:
            try:
                receipts = mod.run(j, cfg)
            except Exception as err:          # a probe bug must not lose the rest of the run
                r = net.Receipt(url=j.url, error=f"probe failed: {type(err).__name__}: {err}"[:300], fetched=net.now())
                receipts = [r]
            ids = [store.add_receipt(db, run_id, name, j.target, r) for r in receipts]
            try:
                found = mod.analyze(j, receipts, case)
            except Exception as err:
                found = [dict(verdict="error", summary=f"{mod.LABEL}: analysis failed ({type(err).__name__}: {err})", detail={})]
            for f in found:
                store.add_finding(db, run_id, name, f.get("target", j.target), f["verdict"], f["summary"], f.get("detail"), ids)
                progress(f"  [{f['verdict']:>11}] {f['summary']}")

    with ThreadPoolExecutor(max_workers=max(1, len(groups))) as pool:
        list(pool.map(work, groups))
    store.finish_run(db, run_id, net.now())
    return run_id


def _label(value):
    words = re.findall("[a-z0-9]+", str(value).lower())
    while words and words[-1] in {"llc", "ltd", "inc", "corporation", "corp", "incorporated"}:
        words.pop()
    return " ".join(words)


def _same_holder(expected, holder):
    """Ignore common legal suffixes but require all remaining words to match."""
    return bool(_label(expected)) and _label(expected) == _label(holder)


def compare(c, findings, case):
    """Only compare labels of the same type. A web host is not a network holder."""
    refs = [f for f in findings if f["verdict"] == "reference"]
    if refs:
        expected = c.attrs.get("vendor" if c.kind in ("mac", "oui") else "network_holder", "")
        names = {_label(f["detail"].get("holder", "")) for f in refs} - {""}
        if _label(expected) and names:
            return "consistent" if all(_same_holder(expected, n) for n in names) else "review"
        return "reference"
    if any(f["verdict"] == "error" or f["detail"].get("incomplete") for f in findings):
        return "inconclusive"
    if any(f["verdict"] == "not_found" for f in findings):
        return "no_match"
    return "not_tested"


def judge(case, findings, issues):
    by_target = {}
    for f in findings:
        by_target.setdefault(f["target"], []).append(f)
    claims = []
    for c in case.claims:
        fs = by_target.get(c.key, [])
        related = [i for i in issues if i["subject"] == c.key and i.get("person", "") == c.person]
        echo = any(i.person == c.person for i in case.by_key(c.key, "input"))
        scope = compare(c, fs, case)
        claims.append(dict(claim=c.key, kind=c.kind, value=c.value, person_id=c.person,
                           person=case.people.get(c.person, {}).get("label", c.person), where=c.where,
                           expected=c.attrs.get("vendor") or c.attrs.get("network_holder") or "",
                           verdict="echo" if echo else scope, reference_verdict=scope, supplied=echo,
                           findings=[f["id"] for f in fs], issues=related,
                           incomplete=any(f["verdict"] == "error" or f["detail"].get("incomplete") for f in fs)))
    events = []
    for e in sorted(case.events, key=lambda x: x.centre.timestamp()):
        relevant = [f for f in findings if f["target"] in e.profile]
        # These probes cannot establish the reported event.
        state = "inconclusive" if relevant and all(f["verdict"] == "error" for f in relevant) else "unverified"
        events.append(dict(id=e.id, start=e.start.isoformat(), end=e.end.isoformat(), hits=e.hits,
                           utc_centre=e.centre.astimezone(timezone.utc).isoformat(), where=e.where,
                           profile=e.profile, people=list(e.people), verdict=state,
                           issues=[i for i in issues if i["subject"] == e.id], note=LOCATION_EVENT_NOTE))
    daily = {}
    for e in case.events:
        day = e.centre.date().isoformat()
        daily[day] = daily.get(day, 0) + e.hits
    return dict(claims=claims, events=events, reported_hits=sum(e.hits for e in case.events), reported_by_center_date=daily)


def discovery(case, verdicts):
    return [
        "One original row per claimed hit, including source, collection time, event time, UTC offset, precision, "
        "client and radio identifiers, and whether each attempt succeeded.",
        "The field or record that joins the observed client to the listed profile at that time, plus the basis "
        "for tying the radio to the reported location.",
        "The original query, supplied inputs, handling of shared accounts and retries, window boundaries and per-profile totals.",
        "The source of each historical record, retention history, original hashes and a reproducible extraction method.",
        "The scoring definition, test population, calibration and false positive rates for any confidence percentage."
    ]
