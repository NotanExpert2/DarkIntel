"""One bounded conclusion per report field, event or explicitly stated row sum."""
from datetime import datetime
from ipaddress import ip_address
import re

from . import model

COLORS = {
    "Supported": ("#087360", "#e0f5ed"),
    "Unsupported": ("#975209", "#fff1d9"),
    "Wrong": ("#b3293a", "#fde8eb"),
    "Unclear": ("#405d83", "#e7eef9")
}
MEANINGS = {
    "Supported": "Evidence agrees with this specific claim.",
    "Unsupported": "The available records do not back this claim.",
    "Wrong": "A direct contradiction is documented.",
    "Unclear": "A check is pending, incomplete or conflicting."
}
NAMES = {"statement": "Other claim", "name": "Name", "alias": "Username", "email": "Email",
         "phone": "Phone", "account_id": "Account ID", "address": "Address", "dob": "Date of birth",
         "mac": "Device address (MAC)", "oui": "Hardware prefix", "url": "Website", "ip": "IP address"}
EVENT_REQUEST = "Request the original rows with client, access point, timestamp, offset and profile link."
ID_REQUEST = "Request an independent, dated record linking this value to the stated profile."


def check_review(entry):
    if "assessment" not in entry:
        return
    a = entry["assessment"]
    if (not isinstance(a, dict) or a.get("finding") not in ("supports", "contradicts")
            or a.get("same_claim") is not True or
            not all(isinstance(a.get(k), str) and a[k].strip() for k in ("cite", "note"))):
        raise model.CaseError("Add a source, explain the evidence and confirm it covers this exact claim and period.")


def item(title, status, why, action, source, where="", assessment=None, receipts=(), demo=False):
    if assessment:
        status2 = "Supported" if assessment["finding"] == "supports" else "Wrong"
        prefix = "Demo reviewer" if demo else "Reviewer"
        basis = f"{prefix} · {assessment['cite']}"
        if status in ("Supported", "Wrong") and status2 != status:
            status, why = "Unclear", f"Sources disagree. {why} {prefix} reports {assessment['note']}"
            action, source = "Compare the cited records for the same period.", source + " / " + basis
        else:
            status, why, source = status2, assessment["note"], basis
            action = "Check the cited record. This assessment was entered by a reviewer."
    return dict(title=title, status=status, why=why, next=action, source=source, where=where,
                receipts=sorted(set(receipts)), reviewer=bool(assessment))


def claim_text(c, case):
    holder = c.attrs.get("vendor" if c.kind in ("mac", "oui") else "network_holder")
    if c.kind == "statement":
        title = c.value
    elif c.kind == "url":
        title = c.value
        if c.attrs.get("reported_ip"):
            title += " · server " + str(c.attrs["reported_ip"])
        else:
            title = "Archived page · " + title
    elif c.kind in ("ip", "mac", "oui"):
        scope = "Network registration" if c.kind == "ip" else "Prefix registration"
        title = f"{scope} · {c.value}" + (f" · {holder}" if holder else "")
    else:
        title = NAMES[c.kind] + " · " + c.value
    if c.kind == "phone":
        for k in ("carrier", "device"):
            if c.attrs.get(k):
                title += " · " + str(c.attrs[k])
    if c.person:
        title = str(case.people[c.person].get("label") or c.person) + " · " + title
    if c.attrs.get("timestamp"):
        title += " · " + str(c.attrs["timestamp"])
    return title


def public_check(c, fs, echo):
    if c.person or c.kind not in ("ip", "url", "oui", "mac"):
        if echo:
            return "Unsupported", "The requester already supplied this value. Repetition adds no independent evidence.", ID_REQUEST, "Original request"
        why = "There is no independent record for this statement." if c.kind == "statement" else "No independent record links this field to the profile."
        if fs:
            why = "An infrastructure record alone cannot establish who used a device or website."
        return "Unsupported", why, ID_REQUEST if c.kind != "statement" else "Compare the claim with a dated original record.", "Submitted material"
    expected_ip = c.attrs.get("reported_ip") if c.kind == "url" else None
    if expected_ip:
        fs = [f for f in fs if f["probe"] == "crawl" and
              (not c.attrs.get("collection") or c.attrs["collection"] == f["detail"].get("collection"))]
    if not fs:
        if echo:
            return "Unsupported", "This field repeats the request. It has no independent match here.", "Check the originating record.", "Original request"
        action = "Choose public records to run an eligible check."
        if c.kind in ("ip", "url") and c.attrs.get("search") is not True:
            action = "Edit this field to allow a lookup only if the value is public."
            if c.kind == "ip" and not ip_address(c.value).is_global:
                action = "This IP is outside the public lookup range. Check an independent local record."
        if expected_ip and not c.attrs.get("collection"):
            action = "Add the crawl collection for the period to check the server IP."
        return "Unclear", "No matching check has run for this field.", action, "No check yet"
    sources = {"crawl": "Common Crawl", "archive": "Wayback", "ipreg": "RDAP", "bssid": "IEEE"}
    source = ", ".join(sorted({sources.get(f["probe"], f["probe"]) for f in fs}))
    if any(f["verdict"] in ("error", "info") or f["detail"].get("incomplete") for f in fs):
        return "Unclear", "The source check failed, was limited or could not resolve the field.", "Review the source details and retry if appropriate.", source
    refs = [f["detail"] for f in fs if f["verdict"] == "reference"]
    if not refs:
        return "Unsupported", "No matching entry appeared in the returned records.", "Check another source or period. Missing records alone cannot disprove it.", source
    stamp = str(c.attrs.get("timestamp", "")).strip()
    if stamp and stamp.lower() not in ("unknown", "n/a", "not applicable"):
        return "Unclear", "A general reference does not establish this specific time.", "Check a source dated to the reported time.", source
    if c.kind == "url":
        caps = [r for d in refs for r in d.get("captures", [])]
        if expected_ip:
            try:
                target = str(ip_address(expected_ip))
            except ValueError:
                return "Unclear", "The comparison IP could not be read.", "Review the recorded server IP.", source
            caps = [r for r in caps if r.get("ip") == target]
            if not caps:
                return "Unsupported", "The returned crawl records do not show that server IP.", "Check a capture from the reported period. Servers can change.", source
        if caps:
            first = caps[0]
            when = first.get("utc", "")[:10]
            if not when and first.get("timestamp"):
                when = datetime.strptime(first["timestamp"], "%Y%m%d%H%M%S").date().isoformat()
            fact = "this server IP" if expected_ip else "this page"
            return "Supported", f"A crawler recorded {fact}" + (f" on {when}." if when else "."), "This cannot establish a person's visit.", source
        return "Unclear", "No dated capture could be read.", "Inspect the archive response.", source
    label = c.attrs.get("network_holder" if c.kind == "ip" else "vendor")
    names = sorted({str(f["holder"]) for f in refs if f.get("holder")})
    follow = "For a historical claim, obtain the registry record from that date."
    if label:
        if not names:
            return "Unclear", "The register lacks an organization name.", follow, source
        normalize = lambda s: re.sub(r"\s+", " ", str(s).strip().casefold())
        if len(names) > 1:
            return "Unclear", "The returned organization names differ.", follow, source
        if normalize(label) != normalize(names[0]):
            return "Unsupported", f"The current register lists {names[0]}. Names and assignments can change.", follow, source
    detail = "The current registry lists " + names[0] + "." if names else "The registry covers this IP range."
    return "Supported", detail, follow, source


def evaluate(case, data):
    rows = []
    demo = case.meta.get("fictional") is True
    found = {f["id"]: f for f in data["findings"]}
    for c, old in zip(case.claims, data["verdicts"]["claims"]):
        fs = [found[n] for n in old["findings"]]
        check_review(c.attrs)
        rows.append(item(claim_text(c, case), *public_check(c, fs, old["supplied"]), c.where,
                         c.attrs.get("assessment"), [n for f in fs for n in f["receipts"]], demo))
    events = case.raw["claims"].get("events", [])
    for e, raw in zip(case.events, events):
        check_review(raw)
        count = f"{e.hits} reported hits" if "hits" in raw else "No count supplied"
        clock = e.centre.strftime("%d %b %Y, %H:%M:%S" if e.centre.second else "%d %b %Y, %H:%M")
        title = f"{count} · {clock} {e.centre.tzname()}" + (f" ±{raw['plus_minus_min']} min" if raw.get("plus_minus_min") else "")
        if e.people:
            title += " · " + ", ".join(e.people)
        why = "A reported count alone cannot establish a connection or presence."
        if "hits" not in raw:
            why = "The report gives no count. The original event records are needed."
        elif len(e.people) > 1:
            why = "A shared total cannot establish which profile made a connection or who was present."
        rows.append(item(title, "Unsupported", why,
                         EVENT_REQUEST, "Reported event", e.where, raw.get("assessment"), demo=demo))
    total = case.meta.get("row_sum")
    if total is not None:
        if type(total) is not int or total < 0:
            raise model.CaseError("The stated sum must be a whole number of zero or more.")
        amount = data["verdicts"]["reported_hits"]
        ready = bool(events) and all("hits" in e for e in events) and case.meta.get("all_rows") is True
        state = ("Supported" if amount == total else "Wrong") if ready else "Unclear"
        why = f"The {len(events)} entered rows add up to {amount}." if ready else "The full list of row counts has not been confirmed."
        rows.append(item(f"Stated sum of all row counts · {total}", state, why,
                         "Check the transcription. Adding rows cannot verify unique events.", "Arithmetic", case.meta.get("sum_where", "")))
    return rows
