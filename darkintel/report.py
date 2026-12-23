"""Self-contained review, raw receipts and reproducible integrity checks."""
from datetime import datetime
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re

from . import VERSION, checks, engine, store, results


def h(value):
    return escape(str(value))


def _run(db, case, run_id):
    row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row or not row["finished"]:
        raise ValueError(f"Missing or unfinished run {run_id}.")
    if row["case_sha256"] != case.sha256 or row["case_id"] != case.meta.get("id", ""):
        raise ValueError(f"Case ID or case digest differs from run {run_id}.")
    return dict(row)


def gather(db, case, run_id):
    """One run, or several runs of the same case (a list of IDs). With several, each source is taken whole from
    the latest selected run that queried it, so a re-run of one source supersedes that source's earlier results."""
    run, runs = None, None
    findings, receipts = [], []
    ids = [] if run_id is None else [run_id] if isinstance(run_id, int) else sorted(set(run_id))
    if ids:
        rows = [_run(db, case, n) for n in ids]
        stored = {row["id"]: store.run_data(db, row["id"]) for row in rows}
        chosen = {}
        for row in rows:
            fs, rs = stored[row["id"]]
            for probe in set(json.loads(row["probes"] or "[]")) | {x["probe"] for x in fs + rs}:
                chosen[probe] = row["id"]
        for row in rows:
            fs, rs = stored[row["id"]]
            findings += [f for f in fs if chosen.get(f["probe"]) == row["id"]]
            receipts += [r for r in rs if chosen.get(r["probe"]) == row["id"]]
        run = rows[-1] if len(rows) == 1 else dict(
            id="+".join(str(r["id"]) for r in rows), case_sha256=case.sha256, case_id=case.meta.get("id", ""),
            plan_sha256="", started=min(r["started"] for r in rows), finished=max(r["finished"] for r in rows),
            version=", ".join(sorted({r["version"] for r in rows})), probes=json.dumps(sorted(chosen)),
            via=rows[0]["via"] if len({r["via"] for r in rows}) == 1 else "mixed")
        if len(rows) > 1:
            runs = [dict(id=r["id"], started=r["started"], version=r["version"], via=r["via"], plan_sha256=r["plan_sha256"],
                         sources=sorted(p for p, n in chosen.items() if n == r["id"])) for r in rows]
        sources = {r["id"]: r["probe"] for r in receipts}
        for f in findings:
            if not f["receipts"] or any(sources.get(n) != f["probe"] for n in f["receipts"]):
                raise ValueError("Missing or cross-run evidence reference.")
    issues = checks.run(case)
    result = engine.judge(case, findings, issues)
    data = dict(tool=f"DarkIntel {VERSION}", case_file_sha256=case.sha256, case=case.meta, run=run,
                issues=issues, issue_counts=checks.summarize(issues), verdicts=result, findings=findings,
                receipts=receipts, discovery=engine.discovery(case, result))
    data["results"] = results.evaluate(case, data)
    if runs:
        data["runs"] = runs
    return data


def digest(body):
    return hashlib.sha256(body).hexdigest()


def filename(r):
    if not re.fullmatch(r"[a-z0-9_]+", r["probe"]) or type(r["id"]) is not int:
        raise ValueError("Invalid receipt identifier.")
    return f"receipts/{r['id']:05d}-{r['probe']}.bin"


def manifest(data):
    core = {k: v for k, v in data.items() if k != "manifest_sha256"}
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    lines = [f"{digest(canonical)}  canonical-report-without-manifest-hash",
             f"{data['case_file_sha256']}  case-input"]
    for r in data["receipts"]:
        lines.append(f"{r['sha256']}  {filename(r)}")
    body = "\n".join(lines) + "\n"
    return body, digest(body.encode())


CSS = """
*{box-sizing:border-box}body{font:15px/1.55 system-ui,sans-serif;color:#1d3444;margin:auto;max-width:1120px;padding:28px 32px 60px}
header{border-top:5px solid #09685e;padding:20px 0 8px}small,.dim{color:#486376;font-size:13px}
h1,h2,h3{line-height:1.18;color:#12304b;letter-spacing:-.025em}h1{font-size:clamp(26px,4vw,38px);margin:9px 0}
h2{margin:34px 0 12px;font-size:21px}p{margin:8px 0 14px}a{color:#065987}li{margin:7px 0}
.tab{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #dae2e6}
th{background:#eef3f6;color:#26465e}td,code{overflow-wrap:anywhere}tr{break-inside:avoid}code{font-size:12px}
.band{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0}.stat{background:#eff5f6;border-radius:6px;padding:12px}
.stat strong{font-size:25px;display:block;line-height:1.2}.flag{font-size:12px;font-weight:650;color:#495b6b}
.good{color:#00634e}.warn{color:#904600}aside{border-left:4px solid #b8802b;background:#fff8eb;padding:12px 16px;margin:14px 0}
details{margin-top:7px}summary{cursor:pointer;color:#155273}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}
@media(max-width:700px){body{padding:14px}.band{grid-template-columns:1fr 1fr}
table,tbody,tr,td{display:block}thead{display:none}tr{padding:8px 0;border-bottom:1px solid #a2b7c3}
td{padding:4px 2px;border:0}td:before{content:attr(data-field);font-size:11px;color:#526f82;
display:block;text-transform:uppercase;font-weight:600;letter-spacing:.04em}
code{word-break:break-all}}
@media print{body{padding:0;font-size:11px}h2{break-after:avoid}table,.dim,small,code,.flag{font-size:10px}.tab{overflow:visible}summary{display:none}a{color:inherit}}
"""


def badge(v):
    style = "good" if v == "consistent" else "warn" if v in ("inconclusive", "review", "error") else ""
    return f'<span class="flag {style}">{h(engine.VERDICTS.get(v, v))}</span>'


def table(headings, rows):
    head = "".join(f"<th>{h(title)}</th>" for title in headings)
    content = "".join("<tr>" + "".join(f'<td data-field="{h(key)}">{v}</td>' for key, v in zip(headings, row)) + "</tr>" for row in rows)
    return f'<div class="tab"><table><thead><tr>{head}</tr></thead><tbody>{content}</tbody></table></div>'


def source(r):
    url = r["url"]
    return f"<code>{h(url)}</code>"


def simple_html(rows):
    cards, lines = [], []
    for state, (fg, bg) in results.COLORS.items():
        count = sum(r["status"] == state for r in rows)
        cards.append(f'<div class="stat" style="color:{fg};background:{bg}"><strong>{count}</strong>{state}</div>')
    for row in rows:
        fg, bg = results.COLORS[row["status"]]
        tag = f'<b style="display:inline-block;padding:4px 8px;border-radius:5px;background:{bg};color:{fg}">{h(row["status"])}</b>'
        links = " ".join(f'<a href="#r{int(n)}">#{int(n)}</a>' for n in row["receipts"])
        lines.append([f'<b>{h(row["title"])}</b><br><small>{h(row["where"])}</small>', tag,
                      f'{h(row["why"])}<br><small>{h(row["source"])} {links}</small>'
                      f'<details><summary>What to check next</summary>{h(row["next"])}</details>'])
    return ('<div class="band">' + "".join(cards) + '</div><h2>Claim results</h2>'
            '<p>Unsupported means the available records do not back the claim. Only a direct contradiction earns Wrong. '
            'Reviewer entries reflect the cited assessment.</p>' + table(["Claim", "Result", "Why"], lines))


def html(data, case=None):
    body, sha = manifest(data)
    meta, result = data["case"], data["verdicts"]
    run = data["run"] or {}
    claims, events = result["claims"], result["events"]
    found = {f["id"]: f for f in data["findings"]}
    title = h(meta.get("title") or meta.get("id") or "Public claim review")
    mode = {"direct": "Public reference checks",
            "mixed": "Combined runs"}.get(run.get("via"), "Local checks only")
    parts = [f"<header><small>{h(data['tool'])} &nbsp; / &nbsp; {mode}</small><h1>{title}</h1>",
             f"<div class='dim'>Run {h(run.get('id', '—'))} &nbsp; · &nbsp; {h(run.get('started', ''))} "
             f"&nbsp; · &nbsp; {h(meta.get('timezone', 'UTC'))}</div></header>"]
    if data.get("runs"):
        parts.append("<aside><b>Combined from several runs.</b> Each source comes whole from the latest run that queried it: "
                     + "; ".join(f"run {h(r['id'])} ({h(r['started'])}, {h(r['version'])}): {h(', '.join(r['sources']) or 'superseded')}"
                                 for r in data["runs"]) + ".</aside>")
    if "results" in data:
        parts.append(simple_html(data["results"]))
        parts.append("<details><summary>Evidence, internal checks and technical details</summary>")
    stats = [(len({f["target"] for f in found.values() if f["verdict"] == "reference"}), "fields with references"),
             (len({n for f in found.values() if f["verdict"] == "error" for n in f["receipts"]}), "receipts with errors"),
             (result["reported_hits"], "reported hits"), (len(events), "reported windows")]
    parts.append('<div class="band">' + "".join(f'<div class="stat"><strong>{h(n)}</strong><small>{label}</small></div>'
                                                 for n, label in stats) + '</div>')
    if events:
        parts.append("<aside><b>Location remains unverified.</b> " + h(engine.LOCATION_EVENT_NOTE) + "</aside>")
    parts.append("<h2>Claim comparison</h2><p class='dim'>A label match concerns the prefix or network only. "
                 "A successful archive entry concerns a crawler capture. Repeated inputs are shown separately.</p>")
    rows = []
    for row in claims:
        refs = []
        for fid in row["findings"]:
            f = found[fid]
            links = " ".join(f'<a href="#r{h(n)}">#{h(n)}</a>' for n in f["receipts"])
            detail = f["detail"]
            facts = {k: v for k, v in detail.items() if k != "captures"}
            if "captures" in detail:
                # Preserve the full list in JSON while keeping large archive indexes readable.
                facts["capture_count"] = len(detail["captures"])
                facts["first_captures"] = detail["captures"][:4]
            more = ""
            if facts:
                more = ("<details><summary>Source details</summary><pre>" +
                        h(json.dumps(facts, indent=2, ensure_ascii=False)) + "</pre></details>")
            refs.append(f'<div>{h(f["summary"])} {links}{more}</div>')
        expected = f'<br>{h(row["expected"])}' if row["expected"] else ""
        status = badge(row["reference_verdict"])
        if row["supplied"]:
            status = badge("echo") + ("<br>" + status if row["reference_verdict"] != "not_tested" else "")
        if row["incomplete"] and row["reference_verdict"] != "inconclusive":
            status += "<br>" + badge("inconclusive")
        rows.append([f'<b>{h(row["value"])}</b>{expected}<br><small>{h(row["where"])} {h(row["person"])}</small>',
                     status, "".join(refs) or "No qualifying source response for this field."])
    parts.append(table(["Report field", "Status", "What the source shows"], rows))
    if events:
        parts.append("<h2>Reported events</h2>")
        rows = []
        for e in events:
            a, b = (datetime.fromisoformat(e[k]) for k in ("start", "end"))
            interval = f"{a.isoformat(sep=' ')} – {b.isoformat(sep=' ')}"
            rows.append([h(e["id"]) + "<br><small>" + h(e["where"]) + "</small>", h(interval), h(e["utc_centre"].replace("+00:00", "Z")),
                         h(", ".join(e["people"]) or "—"), h(e["hits"]), badge(e["verdict"])])
        parts.append(table(["Row", "Local window", "UTC center", "Profiles", "Total", "Event"], rows))
    if data["issues"]:
        parts.append("<h2>Internal checks</h2>" + table(["Check", "Observation", "Page"],
                     [[h(i["kind"]), h(i["text"]), h(i["where"])] for i in data["issues"]]))
    if found:
        parts.append("<h2>Source coverage</h2>")
        coverage = []
        for probe in sorted({f["probe"] for f in found.values()}):
            subset = [f for f in found.values() if f["probe"] == probe]
            ids = {rid for f in subset for rid in f["receipts"]}
            errs = {rid for f in subset if f["verdict"] == "error" for rid in f["receipts"]}
            coverage.append([h(probe), len(ids), len(errs), len({f["target"] for f in subset if f["verdict"] == "reference"})])
        parts.append(table(["Adapter", "Receipts", "Affected by errors", "Distinct fields with references"], coverage))
    parts.append("<h2>Records to request from the vendor</h2><ol>" +
                 "".join(f"<li>{h(s)}</li>" for s in data["discovery"]) + "</ol>")
    parts.append("<h2>Source receipts</h2><p class='dim'>Receipts preserve source responses and request errors. "
                 "A source error leaves the question open. A missing result applies only to the returned records. "
                 "The SHA-256 digests check integrity against a retained copy. They do not certify origin or completeness.</p>")
    rows = []
    for r in data["receipts"]:
        rows.append([f'<span id="r{h(r["id"])}">#{h(r["id"])} {h(r["probe"])}</span><br>{h(r["method"])} {h(r["status"] or "")}',
                     source(r), f'{h(r["fetched"])}<br>{h(r["error"])}<br><code>{h(r["sha256"])}</code>'])
    if rows:
        parts.append(table(["Source", "Request or origin", "Receipt time · UTC and SHA-256"], rows))
    parts.append(f"<p>Case SHA-256<br><code>{h(data['case_file_sha256'])}</code></p><p>Manifest SHA-256<br><code>{sha}</code></p>")
    if "results" in data:
        parts.append("</details>")
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" '
            'content="default-src &#39;none&#39;; style-src &#39;unsafe-inline&#39;">'
            f"<title>{title}</title><style>{CSS}</style><body>{''.join(parts)}</body></html>")
    return page, body, sha


def serialize(data):
    return (json.dumps(data, indent=2, allow_nan=False) + "\n").encode()


def write(db, case, run_id, out_dir, pdf_writer=None):
    data = gather(db, case, run_id)
    if pdf_writer:
        pdf = pdf_writer(data)
        data["pdf_sha256"] = digest(pdf)
    page, body, sha = html(data)
    data["manifest_sha256"] = sha
    out = Path(out_dir).expanduser()
    out.mkdir(parents=True, exist_ok=False, mode=0o700)

    def put(name, content):
        path = out / name
        with path.open("xb") as handle:
            if os.name != "nt":
                path.chmod(0o600)
            handle.write(content)

    (out / "receipts").mkdir(mode=0o700)
    for r in data["receipts"]:
        raw = store.receipt_body(db, r["id"])
        if digest(raw) != r["sha256"]:
            raise ValueError("Receipt changed while exporting.")
        put(filename(r), raw)
    if pdf_writer:
        put("Summary.pdf", pdf)
    put("report.html", page.encode())
    put("report.json", serialize(data))
    put("manifest.txt", body.encode())
    return out, sha


def verify(directory, expected=None):
    """Rebuild this version's report. Treat an independently saved digest as the trust anchor."""
    root = Path(directory).expanduser()
    if store.redirected(root) or not root.is_dir():
        raise ValueError("Invalid report directory.")
    # Check the only permitted subdirectory before walking into it.
    paths = list(root.iterdir())
    receipts = root / "receipts"
    if store.redirected(receipts) or not receipts.is_dir():
        raise ValueError("Invalid receipts folder.")
    paths.extend(receipts.iterdir())
    if any(store.redirected(p) or (p != receipts and not p.is_file()) for p in paths):
        raise ValueError("Unexpected filesystem entry.")
    data = json.loads((root / "report.json").read_bytes())
    page, body, sha = html(data)
    if sha != data["manifest_sha256"] or (expected is not None and sha != expected):
        raise ValueError("Manifest digest mismatch.")
    files = {"report.json": digest(serialize(data)), "manifest.txt": sha, "report.html": digest(page.encode())}
    if "pdf_sha256" in data:
        files["Summary.pdf"] = data["pdf_sha256"]
    files.update({filename(r): r["sha256"] for r in data["receipts"]})
    if {p.relative_to(root).as_posix() for p in paths} != set(files) | {"receipts"}:
        raise ValueError("Missing or unexpected export files.")
    for name, checksum in files.items():
        if digest((root / name).read_bytes()) != checksum:
            raise ValueError(f"Digest mismatch in {name}.")
    return sha
