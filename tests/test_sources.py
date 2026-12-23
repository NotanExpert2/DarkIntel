"""Exercise the four source parsers with invented responses."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from darkintel import engine, model, net, reanalyze, report, store
from darkintel.probes import bssid, crawl, ipreg, archive
from darkintel.probes.common import Job

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
HOME = "https://example.org/"
CDX = [["timestamp", "original", "statuscode", "digest"], ["20230614100500", HOME, "200", "sample"]]


def answer(url, payload, status=200, **headers):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return net.Receipt(url=url, status=status, fetched=net.now(), body=body, headers=headers)


def capture():
    block = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
    header = (
        "WARC/1.0\r\nWARC-Type: response\r\nWARC-Date: 2023-06-14T10:05:00Z\r\n"
        "WARC-Record-ID: <urn:uuid:00000000-0000-0000-0000-000000000001>\r\n"
        f"WARC-Target-URI: {HOME}\r\nWARC-IP-Address: 192.0.2.55\r\n"
        f"Content-Length: {len(block)}\r\n\r\n"
    )
    record = gzip.compress(header.encode() + block + b"\r\n\r\n", mtime=0)
    row = dict(url=HOME, timestamp="20230614100500", status="200", length=str(len(record)), offset="0",
               filename="crawl-data/CC-MAIN-2023-50/segments/123.1/warc/sample.warc.gz")
    return row, record


def fixture(url, **kwargs):
    row, record = capture()
    if url.startswith("https://web.archive.org/"):
        return answer(url, CDX)
    if url.startswith("https://index.commoncrawl.org/"):
        return answer(url, row)
    if url.startswith("https://data.commoncrawl.org/"):
        span = f"0-{len(record)-1}"
        if kwargs["headers"]["Range"] != "bytes=" + span:
            raise AssertionError("Wrong byte range")
        return answer(url, record, 206, **{"content-range": f"bytes {span}/50000"})
    raise AssertionError("Unexpected endpoint")


class SourceTests(TestCase):
    def setUp(self):
        self.case = model.load(EXAMPLES / "public.json")

    def test_export_and_replay(self):
        with TemporaryDirectory() as tmp:
            db = store.open_store(Path(tmp) / "db")
            try:
                ids = []
                with patch.object(net, "fetch", side_effect=fixture), patch.object(crawl.time, "sleep"):
                    for name in ["archive", "crawl", "archive"]:
                        plan = engine.plan(self.case, {}, {name})
                        ids.append(engine.execute(db, self.case, plan, {}, progress=lambda *_: None))
                out, sha = report.write(db, self.case, ids, Path(tmp) / "out")
                with self.assertRaisesRegex(ValueError, "differs"):
                    report.gather(db, model.load(EXAMPLES / "demo.json"), ids)
            finally:
                db.close()
            report.verify(out, sha)
            data = json.loads((out / "report.json").read_bytes())
            self.assertEqual({f["run"] for f in data["findings"]}, set(ids[1:]))
            self.assertTrue(all(f["verdict"] == "reference" for f in data["findings"]))
            detail = next(f["detail"] for f in data["findings"] if f["probe"] == "crawl")
            self.assertEqual(detail["same_ip_count"], 1)
            self.assertEqual(detail["scope"], "crawler_only")
            with patch.object(net, "fetch") as send:
                replay = reanalyze.run(out, self.case)
                self.assertEqual((replay["findings"], replay["receipts"]), (2, 3))
                send.assert_not_called()
            with self.assertRaisesRegex(ValueError, "case file differs"):
                reanalyze.run(out, model.load(EXAMPLES / "demo.json"))
            next((out / "receipts").iterdir()).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Digest mismatch"):
                report.verify(out, sha)

    def test_bad_archive_range(self):
        job = crawl.plan(self.case, {})[0]
        row, record = capture()
        address, _ = crawl.ref(row, job.extra["collection"])
        replies = [answer(job.url, row), answer(address, record, 206, **{"content-range": "bytes 1-2/3"})]
        f = crawl.analyze(job, replies, self.case)[0]
        self.assertEqual(f["verdict"], "error")
        self.assertTrue(f["detail"]["incomplete"])

    def test_mismatched_capture(self):
        row, record = capture()
        for field, value in [("timestamp", "20230614110500"), ("url", "https://example.net/"), ("status", "301")]:
            with self.assertRaises(ValueError):
                crawl.parse_record(record, {**row, field: value}, HOME)
        with self.assertRaises(ValueError):
            crawl.ref({**row, "filename": "../sample.warc.gz"}, "CC-MAIN-2023-50")

    def test_missing_vs_unavailable(self):
        job = crawl.plan(self.case, {})[0]
        missing = answer(job.url, {"message": "No captures found for this URL"}, 404)
        error = answer(job.url, b"Not available", 503)
        self.assertEqual(crawl.analyze(job, [missing], self.case)[0]["verdict"], "not_found")
        self.assertEqual(crawl.analyze(job, [error], self.case)[0]["verdict"], "error")

    def test_archive_filters_and_truncation(self):
        job = archive.plan(self.case, {})[0]
        other = [CDX[0], ["20220614100500", HOME, "200"], ["20230614100500", HOME + "test", "200"]]
        result = archive.analyze(job, [answer(job.url, other)], self.case)[0]
        self.assertEqual(result["verdict"], "not_found")
        partial = CDX + [[], ["next-page"]]
        result = archive.analyze(job, [answer(job.url, partial)], self.case)[0]
        self.assertTrue(result["detail"]["incomplete"])
        self.assertEqual(result["detail"]["captures"][0]["url"], HOME)

    def test_network_range_and_labels(self):
        case = model.load(EXAMPLES / "demo.json")
        job = Job("ipreg", "ip:192.0.2.55", "https://rdap.org/ip/192.0.2.55")
        doc = {"startAddress": "192.0.2.0", "endAddress": "192.0.2.255",
               "entities": [{"roles": ["registrant"], "vcardArray": ["vcard", [["fn", {}, "text", "Sample Grid LLC"]]]}]}
        ref = ipreg.analyze(job, [answer(job.url, doc)], case)[0]
        item = case.by_key(job.target)[0]
        item.attrs["network_holder"] = "Sample Grid"
        self.assertEqual(engine.compare(item, [ref], case), "consistent")
        item.attrs["network_holder"] = "Sample"
        self.assertEqual(engine.compare(item, [ref], case), "review")
        doc["endAddress"] = "192.0.2.12"
        self.assertEqual(ipreg.analyze(job, [answer(job.url, doc)], case)[0]["verdict"], "error")

    def test_block_unsanctioned_referral(self):
        job = Job("ipreg", "ip:192.0.2.55", "https://rdap.org/ip/192.0.2.55")
        for link in ("https://example.org/ip/192.0.2.55", "https://rdap.arin.net/registry/ip/192.0.2.56"):
            with patch.object(net, "fetch", return_value=answer(job.url, {}, 302, location=link)) as fetch:
                ipreg.run(job, {})
                self.assertEqual(fetch.call_count, 1)

    def test_local_prefix_match(self):
        case = model.parse({"case": {}, "inputs": {}, "claims": {"identifiers": [
            {"type": "oui", "value": "00bacc"}, {"type": "mac", "value": "02:00:00:00:00:11"}]}})
        plan = engine.plan(case, {})
        job, = plan["jobs"]
        self.assertEqual(job.url, bssid.OUI)
        self.assertEqual(engine.outbound(case, plan), {})
        csv = b"Assignment,Organization Name\n00BACC,Example Lab\n"
        first, second = bssid.analyze(job, [answer(job.url, csv)], case)
        self.assertEqual(first["detail"]["holder"], "Example Lab")
        self.assertEqual(second["verdict"], "info")
