"""Separate requester inputs from reported claims. Network checks require explicit consent."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit
import hashlib
import json
import re
from zoneinfo import ZoneInfo

ID_TYPES = ("statement", "oui", "phone", "email", "alias", "account_id", "mac", "ip", "url", "dob", "address", "name")


def norm(kind, value):
    """Canonical form used to compare identifiers across inputs, claims and search results."""
    v = str(value or "").strip()
    if kind == "phone":
        d = re.sub(r"\D", "", v)
        return d[1:] if len(d) == 11 and d.startswith("1") else d
    if kind == "mac":
        return re.sub(r"[^0-9a-f]", "", v.lower())
    if kind == "url":
        u = urlsplit(v if "://" in v else "//" + v)
        # Preserve scheme, www and path case for exact archive comparisons.
        return (u.scheme.lower() + "://" if u.scheme else "") + u.netloc.lower() + (u.path or "/")
    if kind == "ip":
        return str(ip_address(v))
    if kind in ("email", "alias"):
        return v.lower()
    if kind == "account_id":
        return v
    if kind in ("address", "name"):
        return re.sub(r"[^a-z0-9]+", " ", v.lower()).strip()
    return v.lower()


@dataclass
class Identifier:
    kind: str
    value: str
    person: str = ""
    source: str = ""          # "input" or "claim"
    where: str = ""           # report page or section
    attrs: dict = field(default_factory=dict)

    @property
    def key(self):
        return f"{self.kind}:{norm(self.kind, self.value)}"


@dataclass
class Event:
    id: str
    start: datetime
    end: datetime
    centre: datetime
    hits: int
    profile: list             # identifier keys
    where: str = ""
    people: tuple = ()


@dataclass
class Case:
    raw: dict
    sha256: str
    tz: ZoneInfo
    people: dict
    inputs: list
    claims: list
    events: list
    devices: list
    markers: list
    frequented: list
    meta: dict

    def by_key(self, key, source=None):
        pool = self.inputs if source == "input" else self.claims if source == "claim" else self.inputs + self.claims
        return [i for i in pool if i.key == key]

    def searchable(self, *, local=False):
        """One job per key. A denial anywhere wins. Echoes stay local."""
        denied = {i.key for i in self.inputs + self.claims if i.attrs.get("search") is False}
        if not local:
            denied.update(i.key for i in self.inputs)
        out = []
        for i in self.claims:
            if i.key in denied:
                continue
            if local:
                if i.kind not in {"oui", "mac"}:
                    continue
            elif i.kind not in {"url", "ip"} or i.attrs.get("search") is not True:
                continue
            elif i.kind == "ip":
                addr = ip_address(i.value)
                if not addr.is_global or addr.is_multicast or addr.is_reserved or getattr(addr, "ipv4_mapped", None):
                    continue
            elif i.kind == "url":
                # Only explicit public home pages. No paths, ports, wildcards or user data.
                u = urlsplit(i.value)
                if (u.scheme not in {"http", "https"} or u.path not in {"", "/"}
                        or not re.fullmatch(r"(?:[a-zA-Z0-9][a-zA-Z0-9-]{0,62}\.)+[a-zA-Z]{2,63}", u.netloc)
                        or u.netloc.lower().endswith((".local", ".internal", ".onion", ".localhost"))):
                    continue
            denied.add(i.key)
            out.append(i)
        return out


class CaseError(ValueError):
    pass


def _dt(text, tz, what):
    if not isinstance(text, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:?\d\d)?", text):
        raise CaseError(f"{what} needs an ISO date and time.")
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as err:
        raise CaseError(f"Invalid {what} time.") from err
    if t.tzinfo is not None:
        return t.astimezone(tz)
    first = t.replace(tzinfo=tz)
    if first.utcoffset() != first.replace(fold=1).utcoffset():
        raise CaseError(f"Ambiguous or nonexistent local time for {what}. Supply an explicit UTC offset.")
    return first


def load(path):
    raw_bytes = Path(path).read_bytes()
    try:
        raw = json.loads(raw_bytes)
    except (ValueError, UnicodeError) as err:
        raise CaseError(f"Case file is not valid JSON: {err}") from None
    return parse(raw, hashlib.sha256(raw_bytes).hexdigest())


def _rows(obj, field):
    rows = obj.get(field, [])
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise CaseError(f"{field} must be an array of objects.")
    return rows


def parse(raw, sha=""):
    if not isinstance(raw, dict) or not all(isinstance(raw.get(k), dict) for k in ("case", "claims", "inputs")):
        raise CaseError("Case file needs case, inputs and claims objects.")
    meta = raw["case"]
    if not isinstance(meta.get("id", ""), str):
        raise CaseError("case.id must be text.")
    try:
        tz = ZoneInfo(meta.get("timezone", "UTC"))
    except (ValueError, KeyError, TypeError):
        raise CaseError("Use an IANA time zone such as Europe/London.") from None
    if not isinstance(meta.get("report", {}), dict):
        raise CaseError("case.report must be an object.")
    if "incident_time" in meta:
        _dt(meta["incident_time"], tz, "incident")
    for a in _rows(meta, "asks"):
        start = _dt(a.get("start"), tz, "ask start")
        end = _dt(a.get("end"), tz, "ask end")
        if start.timestamp() > end.timestamp():
            raise CaseError("Request ends before it starts.")
    people = {}
    for p in _rows(raw, "people"):
        pid = p.get("id")
        if not isinstance(pid, str) or not pid.strip() or pid in people:
            raise CaseError("Person IDs must be unique nonempty strings.")
        if not isinstance(p.get("names", []), list) or not all(isinstance(x, str) for x in p.get("names", [])):
            raise CaseError("Person names must be an array of strings.")
        people[pid] = p

    def ident(d, source, default_where=""):
        kind, v = d.get("type"), d.get("value")
        if kind not in ID_TYPES or not isinstance(v, str) or not v.strip():
            raise CaseError(f"Invalid {kind!r} identifier. Use a nonempty string.")
        if "search" in d and type(d["search"]) is not bool:
            raise CaseError("search must be true or false.")
        v = v.strip()
        if any(ord(ch) < 32 for ch in v):
            raise CaseError("Control characters in identifier.")
        if kind == "oui" and not re.fullmatch("[0-9A-Fa-f]{6}", v):
            raise CaseError("Use six hexadecimal digits for an OUI.")
        if kind == "mac" and not re.fullmatch(r"(?:[0-9a-fA-F]{2}[:. -]?){5}[0-9a-fA-F]{2}", v):
            raise CaseError("Expected a six-byte MAC address.")
        if kind == "phone" and (not re.fullmatch(r"[+0-9(). -]+", v) or not 7 <= len(norm(kind, v)) <= 15):
            raise CaseError("Invalid phone identifier.")
        if kind == "ip":
            try:
                if "%" in v:
                    raise ValueError()
                ip_address(v)
            except ValueError as err:
                raise CaseError("Invalid IP address.") from err
        if kind == "url":
            try:
                u = urlsplit(v if "://" in v else "//" + v)
                if (u.scheme not in ("", "http", "https") or not u.hostname or u.username is not None
                        or any(ch in v for ch in "?#\\ ") or u.port == 0):
                    raise ValueError()
            except ValueError as err:
                raise CaseError("Use a clean HTTP(S) host/path without credentials, parameters or fragments.") from err
        if not norm(kind, v):
            raise CaseError(f"Empty normalized {kind}.")
        pid = d.get("person", "")
        if not isinstance(pid, str) or (pid and pid not in people):
            raise CaseError("Unknown person reference.")
        attrs = {k: val for k, val in d.items() if k not in ("type", "value", "person", "where")}
        return Identifier(kind, v, pid, source, str(d.get("where", default_where)), attrs)

    inputs = [ident(d, "input", "request") for d in _rows(raw["inputs"], "identifiers")]
    c = raw["claims"]
    claims = [ident(d, "claim") for d in _rows(c, "identifiers")]
    devices = _rows(c, "devices")
    for d in devices:
        claims.append(ident(dict(d, type="mac", value=d.get("mac")), "claim"))
    markers = _rows(c, "markers")
    claims.extend(ident(m, "claim") for m in markers)
    frequented = _rows(c, "frequented")
    for d in frequented:
        claims.append(ident(dict(d, type="address", value=d.get("address")), "claim"))
    explicit = {(i.key, i.person) for i in claims}
    events = []
    for n, e in enumerate(_rows(c, "events"), 1):
        centre = _dt(e.get("time"), tz, f"event {n}")
        mins, count = e.get("plus_minus_min", 0), e.get("hits", 0)
        if type(mins) is not int or type(count) is not int or min(mins, count) < 0:
            raise CaseError("Hits and time tolerances must be nonnegative integers.")
        try:
            pm = timedelta(minutes=mins)
            utc = centre.astimezone(timezone.utc)
            start, end = (utc - pm).astimezone(tz), (utc + pm).astimezone(tz)
        except OverflowError:
            raise CaseError("Event window is out of range.") from None
        profile, labels = [], set()
        where = str(e.get("where", ""))
        for p in _rows(e, "profile"):
            i = ident(p, "claim", where)
            profile.append(i.key)
            if i.person:
                labels.add(i.person)
            # A profile reference by itself points at the existing claim. Keep
            # new attributions, explicit page citations, denials and metadata.
            if i not in claims and ((i.key, i.person) not in explicit or "where" in p or i.attrs):
                claims.append(i)
        events.append(Event(f"E{n}", start, end, centre, count, profile, where, tuple(sorted(labels))))
    digest = sha or hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    return Case(raw, digest, tz, people, inputs, claims, events, devices, markers, frequented, meta)
