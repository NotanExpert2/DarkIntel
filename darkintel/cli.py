"""darkintel: review the claims in a third-party OSINT report.

  darkintel verify DIR [--sha256 HASH]    recheck exported evidence and conclusions
  darkintel check  CASE.json              offline: compare the report with the request and with itself
  darkintel plan   CASE.json              preview initial requests and possible follow-ups
  darkintel run    CASE.json [--yes]      run the plan, storing every response
  darkintel report CASE.json -o DIR       write report.html, report.json, manifest.txt and receipts/
"""
import argparse
import os
import sys

from . import VERSION, checks, engine, model, report, store


def _data(a):
    return a.data or str(store.default_dir())


def _case(path):
    try:
        return model.load(path)
    except (OSError, model.CaseError) as err:
        sys.exit(f"darkintel: {err}")


def cmd_check(a):
    case = _case(a.case)
    issues = checks.run(case)
    for i in sorted(issues, key=lambda i: checks.ORDER.index(i["kind"])):
        print(f"{i['kind'].upper():<12} {i['text']}" + (f"  [{i['where']}]" if i["where"] else ""))
    print("\n" + ", ".join(f"{k}: {v}" for k, v in checks.summarize(issues).items() if v))


def _plan(a):
    case = _case(a.case)
    cfg = engine.config_from_env(os.environ, vars(a))
    only = {name.strip() for name in a.probes.split(",")} if a.probes else None
    return case, cfg, engine.plan(case, cfg, only)


def show_plan(case, p, verbose=False):
    print(f"Plan {p['sha256'][:16]}: {len(p['jobs'])} initial request(s) from {', '.join(p['probes']) or 'no probes'}")
    for name, why in p["skipped"].items():
        print(f"  skipped {name}: {why}")
    print("\nIdentifiers that will leave this machine, and where they go:")
    outbound = engine.outbound(case, p)
    if not outbound:
        print("  No identifiers. The registry download, if selected, uses a fixed URL.")
    for target, hosts in outbound.items():
        print(f"  {target:<48} -> {', '.join(hosts)}")
    print("Review URLs and identifiers before sending. Archives receive eligible URLs. Network services may log requests.")
    if any(job.probe == "archive" for job in p["jobs"]):
        print("Wayback may return continuation keys for additional pages.")
    if any(job.probe == "crawl" for job in p["jobs"]):
        print("Archive records can also be retrieved from data.commoncrawl.org.")
    if any(job.probe == "ipreg" for job in p["jobs"]):
        print("RDAP can refer the lookup to an Internet number registry.")
    if verbose:
        for j in p["public"]:
            print(f"  {j['probe']:<8} {j['method']:<4} {j['url']}")


def cmd_plan(a):
    case, _, p = _plan(a)
    show_plan(case, p, a.verbose)


def cmd_run(a):
    case, cfg, p = _plan(a)
    show_plan(case, p, True)
    if not p["jobs"]:
        sys.exit("Nothing to run.")
    if not a.yes:
        if not sys.stdin.isatty():
            sys.exit("Refusing to send identifiers without confirmation. Re-run with --yes after reviewing the plan.")
        if input("\nSend these requests and the listed follow-ups? Type yes: ").strip().lower() != "yes":
            sys.exit("Cancelled. Nothing was sent.")
    db = store.open_store(_data(a))
    try:
        run_id = engine.execute(db, case, p, cfg)
        findings, _ = store.run_data(db, run_id)
        incomplete = any(f["verdict"] == "error" or f["detail"].get("incomplete") for f in findings)
    finally:
        db.close()
    print(f"Run {run_id} finished. Use the report command to review the result.")
    if incomplete:
        print("Source coverage is incomplete.")
        raise SystemExit(2)


def cmd_report(a):
    case = _case(a.case)
    db = store.open_store(_data(a))
    try:
        ids = [int(n) for n in a.run.split(",")] if a.run else None
        run = store.latest_run(db, case.sha256) if ids is None else {"id": ids[0] if len(ids) == 1 else ids}
        out, sha = report.write(db, case, run["id"] if run else None, a.out)
        report.verify(out, sha)
    finally:
        db.close()
    print(f"Wrote {out}/report.html (manifest {sha})" + ("" if run else "  [no run found: offline checks only]"))


def cmd_verify(a):
    print("Verified export", report.verify(a.directory, a.sha256))
    if not a.sha256:
        print("Internal consistency only. Supply --sha256 with an independently saved manifest digest.")
    if a.reanalyze:
        from . import reanalyze
        case = _case(a.case) if a.case else None
        checked = reanalyze.run(a.directory, case)
        print(f"Re-derived {checked['findings']} finding(s) from {checked['receipts']} preserved receipt(s): "
              f"facts identical (export made by {checked['export_version'] or 'unknown version'}).")
        if checked["reworded"]:
            print(f"{checked['reworded']} summary text(s) are worded differently by this version; the facts match.")
        if checked["unchecked"]:
            print("Saved fields this version no longer derives, so not re-checked: " + ", ".join(checked["unchecked"]))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="darkintel", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"DarkIntel {VERSION}")
    ap.add_argument("--data", help="private SQLite directory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("verify")
    s.add_argument("directory")
    s.add_argument("--sha256")
    s.add_argument("--reanalyze", action="store_true", help="re-run each source parser on the preserved bytes and compare")
    s.add_argument("--case", help="case file for --reanalyze")
    s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("check")
    s.add_argument("case")
    s.set_defaults(fn=cmd_check)
    for name, fn in (("plan", cmd_plan), ("run", cmd_run)):
        s = sub.add_parser(name)
        s.add_argument("case")
        s.add_argument("--probes", help="comma list of bssid,ipreg,archive,crawl (default bssid)")
        if name == "plan":
            s.add_argument("-v", "--verbose", action="store_true")
        if name == "run":
            s.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
        s.set_defaults(fn=fn)
    s = sub.add_parser("report")
    s.add_argument("case")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--run", help="run ID, or several comma-separated: each source is taken from the latest run that queried it")
    s.set_defaults(fn=cmd_report)
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (ValueError, OSError, KeyError, TypeError) as err:
        sys.exit(f"darkintel: {err}")


if __name__ == "__main__":
    main()
