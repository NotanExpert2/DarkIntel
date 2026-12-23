"""Re-derive exported source findings from preserved responses, with no network access.

Compare targets, verdicts and structured details. Allow wording changes and report
any fields the current parser no longer returns. The manifest needs an independent
digest to detect replacement of the entire export.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path

from . import engine, net, report
from .probes import BY_NAME

# Explanatory text, not facts. Everything else in a finding's detail is compared.
DESCRIPTIVE = frozenset({"note", "source", "explanation"})


def _canon(value):
    return json.dumps(value, sort_keys=True)


def facts(f):
    detail = f.get("detail") or {}
    return f["target"], f["verdict"], {k: _canon(v) for k, v in detail.items() if k not in DESCRIPTIVE}


def compare(saved, again):
    """Match saved findings to re-derived ones by target and verdict, then compare shared detail fields.
    Returns (unchecked field names, reworded count). Raises ValueError on any factual difference."""
    a, b = [(facts(f), f) for f in saved], [(facts(f), f) for f in again]
    count = lambda rows: Counter((t, v) for (t, v, _), _f in rows)
    if count(a) != count(b):
        raise ValueError(f"different targets or verdicts: saved {sorted(count(a).items())}, now {sorted(count(b).items())}")
    unchecked, reworded, pool = set(), 0, list(b)
    for (target, verdict, detail), original in a:
        candidates = [x for x in pool if x[0][0] == target and x[0][1] == verdict]
        match = next((x for x in candidates if all(x[0][2].get(k, v) == v for k, v in detail.items())), None)
        if match is None:
            other = candidates[0][0][2]
            changed = sorted(k for k in detail if k in other and other[k] != detail[k])
            raise ValueError(f"{target} ({verdict}): field(s) {', '.join(changed) or '?'} differ")
        unchecked.update(k for k in detail if k not in match[0][2])
        reworded += original.get("summary") != match[1].get("summary")
        pool.remove(match)
    return unchecked, reworded


def _job(jobs, rows):
    if not rows or rows[0]["url"] not in jobs:
        raise ValueError("Unrecognized source request.")
    job = jobs[rows[0]["url"]]
    if any(r["target"] != job.target or r["probe"] != job.probe for r in rows):
        raise ValueError("Receipt group has a different target or source.")
    return job


def run(directory, case=None):
    root = Path(directory).expanduser()
    report.verify(root)
    data = json.loads((root / "report.json").read_bytes())
    run_row = data.get("run") or {}
    if not run_row:
        raise ValueError("This export has no source run to re-analyze.")
    if case is None:
        raise ValueError("Supply --case with the original JSON input.")
    if case.sha256 != data["case_file_sha256"]:
        raise ValueError("The case file differs from the one this export was made from.")
    probes = json.loads(run_row.get("probes") or "[]")
    cfg = {}
    jobs = {j.url: j for j in engine.plan(case, cfg, set(probes))["jobs"]}
    receipts = {r["id"]: r for r in data["receipts"]}
    groups = {}
    for f in data["findings"]:
        groups.setdefault(tuple(f["receipts"]), []).append(f)
    if {i for ids in groups for i in ids} != set(receipts):
        raise ValueError("Unreferenced or missing receipt.")
    checked, unchecked, reworded, problems = 0, set(), 0, []
    for ids, saved in groups.items():
        rows = [receipts[i] for i in ids]
        job = _job(jobs, rows)
        rebuilt = []
        for r in rows:
            body = (root / report.filename(r)).read_bytes()
            if hashlib.sha256(body).hexdigest() != r["sha256"]:
                raise ValueError(f"Receipt {r['id']} failed its SHA-256 check.")
            rebuilt.append(net.Receipt(url=r["url"], method=r["method"], status=r["status"], fetched=r["fetched"],
                                       body=body, headers=r.get("headers", {}), sha256=r["sha256"], error=r["error"], via=r["via"]))
        again = [dict(f, target=f.get("target", job.target)) for f in BY_NAME[rows[0]["probe"]].analyze(job, rebuilt, case)]
        try:
            skipped, changed = compare(saved, again)
        except ValueError as err:
            problems.append(f"receipt(s) {list(ids)} [{rows[0]['probe']}]: {err}")
            continue
        unchecked |= {f"{rows[0]['probe']}.{k}" for k in skipped}
        reworded += changed
        checked += len(saved)
    if problems:
        raise ValueError(f"{len(problems)} receipt group(s) no longer produce the saved findings "
                         f"({checked} finding(s) did):\n  " + "\n  ".join(problems))
    return dict(findings=checked, receipts=len(receipts), unchecked=sorted(unchecked), reworded=reworded,
                export_version=data.get("tool", ""))
