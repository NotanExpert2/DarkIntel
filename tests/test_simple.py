"""Fictional data only. All lookups below use in-memory fixtures."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest
from unittest.mock import patch

from darkintel import model, report, results
# Qt's Windows offscreen backend cannot supply usable fonts for text PDFs.
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
try:
    import PySide6
except ModuleNotFoundError:
    PySide6 = None
if PySide6:
    from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QPushButton, QTableWidget
    from pypdf import PdfReader, PdfWriter
    from darkintel import desktop, forms, pdfio

DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo.json"


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.raw = model.load(DEMO).raw

    def rows(self):
        return report.gather(None, model.parse(self.raw), None)["results"]

    def test_four_labels_and_scope(self):
        rows = self.rows()
        self.assertEqual([r["status"] for r in rows], ["Unsupported", "Supported", "Unclear",
                          "Unclear", "Unsupported", "Unsupported", "Wrong"])
        self.assertIn("requester", rows[0]["why"])
        self.assertTrue(rows[1]["reviewer"])
        self.assertIn("reviewer", rows[1]["source"])
        self.assertEqual(rows[-1]["source"], "Arithmetic")
        self.assertTrue(all(r["next"] and r["why"] for r in rows))

    def test_row_total_requires_all_rows(self):
        self.raw["case"]["all_rows"] = False
        self.assertEqual(self.rows()[-1]["status"], "Unclear")
        self.raw["case"].update(row_sum=5, all_rows=True)
        self.assertEqual(self.rows()[-1]["status"], "Supported")
        del self.raw["claims"]["events"][0]["hits"]
        self.assertEqual(self.rows()[-1]["status"], "Unclear")

    def test_documented_contradiction_and_missing_citation(self):
        a = self.raw["claims"]["identifiers"][1]["assessment"]
        a.update(finding="contradicts", note="Different value in the original record.")
        self.assertEqual(self.rows()[1]["status"], "Wrong")
        for key in ("same_claim","cite","note"):
            with self.subTest(key=key), self.assertRaises(model.CaseError):
                results.check_review({"assessment":dict(a, **{key: ""})})
        r = results.item("Field", "Supported", "Agreement", "Check dates", "Record", assessment=a)
        self.assertEqual(r["status"], "Unclear")

    def test_limits_of_current_registry(self):
        c = model.Identifier("ip", "192.0.2.55", attrs={"network_holder":"Example"})
        f = dict(probe="ipreg", verdict="reference", detail={"holder":"Example"})
        def status():
            return results.public_check(c,[f],False)[0]
        self.assertEqual(status(),"Supported")
        c.attrs["timestamp"] = "2023-06-14"
        self.assertEqual(status(),"Unclear")
        del c.attrs["timestamp"]
        f["detail"]["holder"] = "Other"
        self.assertEqual(status(),"Unsupported")
        c.person = "K"
        f["detail"]["holder"] = "Example"
        self.assertEqual(status(),"Unsupported")

    def test_archive_exact_field_and_partial_results(self):
        c = model.Identifier("url", "https://example.org/")
        f = dict(probe="archive",verdict="reference",detail={"captures":[{"timestamp":"20230614105545"}]})
        def status():
            return results.public_check(c,[f],False)[0]
        self.assertEqual(status(),"Supported")
        c.attrs["reported_ip"] = "192.0.2.55"
        self.assertEqual(status(),"Unclear")
        f.update(probe="crawl")
        self.assertEqual(status(),"Unsupported")
        f["detail"]["captures"][0]["ip"] = c.attrs["reported_ip"]
        self.assertEqual(status(),"Supported")
        f["detail"]["incomplete"] = True
        self.assertEqual(status(),"Unclear")
        f.update(verdict="error",detail={})
        self.assertEqual(status(),"Unclear")
        f.update(verdict="not_found")
        self.assertEqual(status(),"Unsupported")

    def test_earlier_export_without_results(self):
        c = model.parse(self.raw)
        legacy = report.gather(None,c,None)
        del legacy["results"]
        with TemporaryDirectory() as tmp, patch.object(report,"gather",return_value=legacy):
            folder, digest = report.write(None,c,None,Path(tmp)/"legacy")
            self.assertEqual(report.verify(folder,digest),digest)


@unittest.skipUnless(PySide6, "Optional Qt runtime")
class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(desktop.STYLE)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.win = desktop.Window(self.root/"db",home=True)
        self.win.show()
        self.addCleanup(self.win.close)

    def test_form_to_local_result(self):
        editor = forms.Builder(self.win,desktop.BLANK)
        editor.show()
        entry = forms.Entry(editor,"claim",{})
        entry.show()
        self.app.processEvents()
        self.assertFalse(entry.form.isRowVisible(entry.fields["reported_ip"]))
        entry.fields["value"].setText("The kiosk was open.")
        entry.fields["where"].setText("Page 2")
        with patch.object(forms,"warn") as warning:
            entry.submit()
            warning.assert_not_called()
            editor.groups["claim"].append(entry.result_row)
            path = self.root/"saved.json"
            with patch.object(QFileDialog,"getSaveFileName",return_value=(str(path),"")):
                editor.save()
            warning.assert_not_called()
        self.win.open_path(path)
        row, = self.win.data["results"]
        self.assertEqual(row["title"],"The kiosk was open.")
        self.assertEqual(row["where"],"Page 2")
        self.assertEqual(row["status"],"Unsupported")

    def test_time_zone_and_clock_input(self):
        editor = forms.Builder(self.win,desktop.BLANK)
        editor.show()
        with self.assertRaisesRegex(ValueError, "time zone"):
            editor.zone()
        editor.zone_box.setCurrentText("Europe/London")
        entry = forms.Entry(editor,"event",{})
        entry.show()
        entry.fields["time"].setText("07/18/2025 2:30 PM")
        entry.fields["hits"].setText("3")
        with patch.object(forms,"warn") as warning:
            entry.submit()
            warning.assert_not_called()
        editor.groups["event"].append(entry.result_row)
        self.assertEqual(model.parse(editor.build()).events[0].centre.hour,14)
        editor.reject()

    def test_filters(self):
        self.win.demo()
        view = self.win.scroll.widget()
        table = view.findChild(QTableWidget)
        def count():
            return sum(not table.isRowHidden(i) for i in range(table.rowCount()))
        def click(text):
            next(b for b in view.findChildren(QPushButton) if b.text().endswith(text)).click()
        click("Wrong")
        self.assertEqual(count(),1)
        click("Show all")
        self.assertEqual(count(),7)
        view.findChild(QLineEdit).setText("library register")
        self.assertEqual(count(),1)

    def test_suggestions_and_original_first(self):
        suggestions = list(pdfio.candidates("https://example.org/ 192.0.2.55\n"
            "2025-07-18 14:30 (+/- 12 minutes) local time Total of 3",3))
        self.assertEqual(len(suggestions),3)
        dlg = forms.ImportReview(self.win,suggestions,[1])
        self.assertFalse(dlg.chosen())
        dlg.select(True)
        draft = deepcopy(desktop.BLANK)
        dlg.apply(draft,"a"*64)
        self.assertFalse(model.parse(draft).searchable())
        dlg.allow.setChecked(True)
        draft = deepcopy(desktop.BLANK)
        dlg.apply(draft,"b"*64)
        self.assertEqual([i.value for i in model.parse(draft).searchable()],["https://example.org/"])
        dlg.role.setCurrentIndex(1)
        first = deepcopy(desktop.BLANK)
        dlg.apply(first,"c"*64)
        editor = forms.Builder(self.win,first,"request")
        self.assertEqual(editor.tabs.currentIndex(),1)
        self.assertEqual(len(model.parse(editor.build()).inputs),2)
        self.assertFalse(first["claims"]["events"])
        dlg.role.setCurrentIndex(0)
        dlg.apply(first,"b"*64)
        self.assertFalse(model.parse(first).searchable())
        self.assertEqual(first["claims"]["events"][0]["hits"],3)

    def test_pdf_summary_reopens_and_tamper_is_detected(self):
        self.win.demo()
        out, digest = desktop.export_review(self.win.db,self.win.case,None,self.root/"output")
        pdf = out/"Summary.pdf"
        self.assertEqual(PdfReader(str(pdf),strict=True).metadata.title,"Claim results")
        suggestions, empty, _ = pdfio.extract(pdf)
        self.assertFalse(empty)
        self.assertIn("ip",[r["type"] for r,_ in suggestions])
        pdf.write_bytes(pdf.read_bytes()+b"x")
        with self.assertRaisesRegex(ValueError,"Summary.pdf"):
            report.verify(out,digest)

    def test_many_rows_and_scan(self):
        self.win.demo()
        data = deepcopy(self.win.data)
        data["results"] *= 5
        pdf = self.root/"many.pdf"
        pdf.write_bytes(pdfio.summary(data))
        pages = PdfReader(str(pdf),strict=True).pages
        self.assertGreater(len(pages),1)
        self.assertIn("35.",pages[-1].extract_text())
        writer = PdfWriter()
        writer.add_blank_page(width=200,height=200)
        scan = self.root/"scan.pdf"
        with scan.open("wb") as f:
            writer.write(f)
        self.assertEqual(pdfio.extract(scan)[:2],([], [1]))
