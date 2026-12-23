"""Fictional examples only. No test depends on a live service."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from darkintel import checks, cli, engine, model, net, report, store

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ALL = {"ipreg", "archive", "crawl", "bssid"}


def case_with(*items):
    return model.parse({"case": {}, "inputs": {}, "claims": {"identifiers": list(items)}})


class OfflineTests(TestCase):
    def setUp(self):
        self.demo = model.load(EXAMPLES / "demo.json")

    def test_demo(self):
        issues = checks.run(self.demo)
        counts = checks.summarize(issues)
        self.assertEqual((counts["echo"], counts["consistent"], counts["scope"]), (1, 1, 2))
        result = engine.judge(self.demo, [], issues)
        self.assertEqual(result["reported_hits"], 5)
        self.assertTrue(all(r["verdict"] == "unverified" for r in result["events"]))
        self.assertEqual(result["events"][1]["end"], "2023-06-14T11:33:00+01:00")
        self.assertEqual(result["events"][0]["utc_centre"], "2023-06-14T10:05:00+00:00")

    def test_clock_change(self):
        raw = self.demo.raw
        for ambiguous in ["2023-10-29T01:25", "2023-03-26T01:25"]:
            raw["claims"]["events"][0]["time"] = ambiguous
            with self.assertRaises(model.CaseError):
                model.parse(raw)
        raw["claims"]["events"][0]["time"] = "2023-10-29T01:05:00+00:00"
        event = model.parse(raw).events[0]
        self.assertEqual(event.end.timestamp() - event.start.timestamp(), 24 * 60)

    def test_validation(self):
        for kind, v in [("url", "https://example.org/?q=sample"), ("url", "https://login@example.org/"),
                        ("mac", "00:01"), ("ip", "127.0.0.999")]:
            with self.assertRaises(model.CaseError):
                case_with({"type": kind, "value": v})
        with self.assertRaises(model.CaseError):
            case_with({"type": "url", "value": "https://example.org", "search": "yes"})
        for invalid in [-1, True, 0.5]:
            self.demo.raw["claims"]["events"][0]["hits"] = invalid
            with self.assertRaises(model.CaseError):
                model.parse(self.demo.raw)

    def test_identifiers_stay_local(self):
        items = [dict(type=k, value=v, search=True) for k, v in [
            ("email", "sample@example.org"), ("name", "Kiosk"), ("alias", "sample"),
            ("phone", "+1 202 555 0100"), ("account_id", "sample-37"),
            ("ip", "192.0.2.55"), ("ip", "127.0.0.1"), ("ip", "::1"),
            ("url", "https://example.org/private"), ("url", "https://sample.local/"),
            ("url", "http://example.org:8080/")]]
        items.append(dict(type="url", value="https://example.net/"))
        for c in (case_with(*items), self.demo):
            self.assertFalse(engine.plan(c, {}, ALL)["jobs"])

    def test_denial_and_supplied_inputs_override_opt_in(self):
        raw = model.load(EXAMPLES / "public.json").raw
        duplicate = {"type": "url", "value": "https://EXAMPLE.org", "search": False}
        raw["claims"]["identifiers"] = [duplicate]
        self.assertEqual(engine.plan(model.parse(raw), {}, ALL)["jobs"], [])
        raw["claims"]["identifiers"] = []
        duplicate.pop("search")
        raw["inputs"]["identifiers"] = [duplicate]
        self.assertEqual(engine.plan(model.parse(raw), {}, ALL)["jobs"], [])

    def test_plan_is_local(self):
        c = model.load(EXAMPLES / "public.json")
        self.assertFalse(engine.plan(c, {})["jobs"])
        self.assertFalse(engine.plan(c, {"tor": True}, ALL)["jobs"])
        with patch.object(net, "fetch") as fetch, redirect_stdout(StringIO()) as output, patch.dict("os.environ", clear=True):
            cli.main(["plan", str(EXAMPLES / "public.json"), "--probes", "archive,crawl", "-v"])
            fetch.assert_not_called()
            self.assertNotIn("192.0.2.55", output.getvalue())
            self.assertIn("from=2023&to=2023", output.getvalue())

    def test_noninteractive_requires_consent(self):
        with patch.object(net, "fetch") as fetch, redirect_stdout(StringIO()), patch.dict("os.environ", clear=True), \
                patch("sys.stdin.isatty", return_value=False), self.assertRaisesRegex(SystemExit, "confirmation"):
            try:
                cli.main(["run", str(EXAMPLES / "public.json"), "--probes", "crawl"])
            finally:
                fetch.assert_not_called()

    def test_plan_mutation(self):
        c = model.load(EXAMPLES / "public.json")
        p = engine.plan(c, {}, ALL)
        p["jobs"][0].url = "https://invalid.example.org/"
        with self.assertRaisesRegex(ValueError, "plan changed"):
            engine.execute(None, c, p, {})

    def test_fetch_rejects_other_destinations(self):
        with patch("http.client.HTTPSConnection") as conn:
            for url in ("http://rdap.org/", "https://rdap.org.example.org/", "https://example.org/"):
                self.assertIn("destination", net.fetch(url).error)
            conn.assert_not_called()

    def test_export_round_trip_and_tamper(self):
        self.demo.raw["case"]["title"] = "<script>demo()</script>"
        c = model.parse(self.demo.raw)
        with tempfile.TemporaryDirectory() as tmp:
            db = store.open_store(Path(tmp) / "db")
            try:
                out, sha = report.write(db, c, None, Path(tmp) / "review")
                self.assertEqual(report.verify(out, sha), sha)
                page = (out / "report.html").read_text(encoding="utf-8")
                self.assertNotIn("<script>", page)
                self.assertIn("&lt;script&gt;", page)
                self.assertEqual(json.loads((out / "report.json").read_bytes())["verdicts"]["reported_hits"], 5)
                with self.assertRaises(FileExistsError):
                    report.write(db, c, None, out)
                with self.assertRaises(ValueError):
                    report.verify(out, "0" * 64)
                (out / "report.html").write_text("changed")
                with self.assertRaises(ValueError):
                    report.verify(out)
            finally:
                db.close()
