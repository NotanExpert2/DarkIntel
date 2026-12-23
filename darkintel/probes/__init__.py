"""Reference sources with separate planning, capture and replay stages."""
from . import archive, bssid, ipreg, crawl

ALL = [bssid, ipreg, archive, crawl]
BY_NAME = {p.NAME: p for p in ALL}
