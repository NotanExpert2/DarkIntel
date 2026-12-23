from dataclasses import dataclass, field


@dataclass
class Job:
    probe: str
    target: str            # normalized claim key
    url: str
    note: str = ""
    method: str = "GET"
    extra: dict = field(default_factory=dict)

    def public(self):
        return dict(probe=self.probe, target=self.target, method=self.method, url=self.url, note=self.note)


def ident(case, key):
    hits = case.by_key(key, "claim")
    return hits[0] if hits else None
