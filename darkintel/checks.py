"""Mechanical comparisons within a transcription. No network or identity inference."""
from datetime import date
import re

from . import model

ORDER = ("review", "echo", "consistent", "gap", "unanchored", "scope", "info")


def summarize(rows):
    return {kind: sum(r["kind"] == kind for r in rows) for kind in ORDER}


def run(case):
    rows = []

    def add(kind, text, subject="", where="", person=""):
        row = dict(kind=kind, text=text, where=where, subject=subject, person=person)
        if row not in rows:
            rows.append(row)

    for c in case.claims:
        def note(kind, text):
            add(kind, text, c.key, c.where, c.person)

        for i in case.by_key(c.key, "input"):
            if i.person != c.person:
                note("review", f"The request contains {c.value} with a different or missing profile label.")
                continue
            note("echo", f"The requester already supplied {c.value} ({i.where}).")
            for field in ("vendor", "carrier", "device"):
                a, b = i.attrs.get(field), c.attrs.get(field)
                if a and b and str(a).casefold() != str(b).casefold():
                    note("review", f"{c.value} has different {field} labels ({a} and {b}). Check the effective dates and source fields.")
        if c.kind == "alias" and c.person and any(
                i.kind == "email" and i.person == c.person and i.value.partition("@")[0].lower() == c.value.lower()
                for i in case.claims):
            note("consistent", "This alias repeats the email username for the same profile. These are dependent fields.")
        if c.kind == "mac":
            if str(c.attrs.get("ssid") or "").lower() in ("", "unknown", "unavailable"):
                note("gap", f"SSID is {c.attrs.get('ssid') or 'missing'}. Verify which radio, if any, used this MAC.")
            if str(c.attrs.get("active")).lower() in ("no", "false"):
                note("gap", "Check when the device was marked inactive. Its status at a different time remains unknown.")
        if c.kind == "account_id" or c.attrs.get("provider_id"):
            note("unanchored", "The account ID needs a dated source linking the account to this profile.")
        t = str(c.attrs.get("timestamp", "")).strip()
        if t and re.fullmatch(r"\d{1,4}[-/]\d\d?[-/]\d{1,4}", t):
            note("unanchored", f"{c.value} has a date with no time of day. A minute-level comparison is unavailable.")
        elif c.kind in ("ip", "url") and t.lower() in ("", "n/a", "not applicable", "unknown"):
            note("unanchored", f"{c.value} lacks a dated client request. A registry or archive can check only infrastructure.")

    if not case.events:
        return rows
    keys = {k for e in case.events for k in e.profile}
    for i in case.inputs:
        if i.kind == "phone" and i.key not in keys:
            add("gap", f"The supplied phone for {case.people.get(i.person, {}).get('label', i.person) or 'an unlabeled profile'} "
                "is absent from the event rows. Another number could refer to another device.", i.key, i.where, i.person)
    incident = case.meta.get("incident_time")
    created = (case.meta.get("report") or {}).get("created")
    if incident and created:
        t = model._dt(incident, case.tz, "incident").date()
        try:
            d = date.fromisoformat(created)
            days = (d - t).days
            add("unanchored", f"The report date is {days} days from the incident. Check the original collection dates and retention history.")
        except (TypeError, ValueError):
            add("review", "Check the format of the report creation date.")
    asks = [(model._dt(a["start"], case.tz, "start").timestamp(), model._dt(a["end"], case.tz, "end").timestamp())
            for a in case.meta.get("asks", [])]
    for n, e in enumerate(case.events):
        lo, hi = e.start.timestamp(), e.end.timestamp()
        if asks and not any(a <= lo and hi <= b for a, b in asks):
            add("scope", f"{e.id} falls partly or entirely outside the requested time range. Check the individual timestamps.", e.id, e.where)
        if len(e.people) > 1:
            add("gap", f"{e.id} lists several profiles with one total of {e.hits}. The per-profile counts are unknown.", e.id, e.where)
        for other in case.events[:n]:
            if max(lo, other.start.timestamp()) <= min(hi, other.end.timestamp()):
                add("scope", f"{other.id} and {e.id} touch or overlap. Check for duplicate observations before adding totals.", e.id, e.where)
    return rows
