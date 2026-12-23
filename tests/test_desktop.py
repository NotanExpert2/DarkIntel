"""Offline desktop tests. The CLI test suite can also run without Qt installed."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

# Qt's Windows offscreen backend cannot supply usable fonts for text PDFs.
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if os.name == "nt" else "offscreen")
try:
    import PySide6
except ModuleNotFoundError:
    PySide6 = None
if PySide6:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QElapsedTimer
    from darkintel import desktop, net, report, reanalyze


@unittest.skipUnless(PySide6, "Optional Qt runtime")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(desktop.STYLE)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.window = desktop.Window(self.path / "db")
        self.window.resize(1120, 785)
        self.window.show()
        self.addCleanup(self.window.close)

    def test_builtin_demo(self):
        with patch.object(net, "fetch") as fetch:
            for index in range(len(desktop.PAGES)):
                self.window.tabs.button(index).click()
                self.app.processEvents()
                self.assertEqual(index, self.window.page)
                self.assertFalse(self.window.grab().isNull())
            self.assertEqual(self.window.data["issue_counts"]["scope"], 2)
            path, digest = desktop.export_review(self.window.db, self.window.case, None, self.path / "report")
            self.assertEqual(report.verify(path, digest), digest)
            fetch.assert_not_called()

    def test_open_invalid_keeps_previous(self):
        bad = self.path / "bad.json"
        bad.write_text("[]")
        with patch.object(desktop, "information") as message:
            self.window.open_path(bad)
            message.assert_called_once()
        self.assertEqual(self.window.path, desktop.DEMO)

    def test_reject_and_confirm(self):
        win = self.window
        win.open_path(desktop.PUBLIC)
        win.navigate(3)
        self.assertFalse(win.run_btn.isEnabled())
        with patch.object(net, "fetch") as fetch, patch.object(desktop, "information", return_value=False):
            win.opts["archive"].click()
            self.assertTrue(win.run_btn.isEnabled())
            self.assertNotIn("192.0.2.55", win.preview_text.toPlainText())
            win.run_btn.click()
            fetch.assert_not_called()
        url = win.plan["jobs"][0].url
        with patch.object(net, "fetch", return_value=net.Receipt(url=url, status=200, body=b"[]", fetched=net.now())) as fetch, \
                patch.object(desktop, "information", return_value=True):
            win.run_btn.click()
            timer = QElapsedTimer()
            timer.start()
            while win.worker and timer.elapsed() < 5000:
                self.app.processEvents()
            self.assertIsNone(win.worker)
            fetch.assert_called_once()
        self.assertEqual(win.data["findings"][0]["verdict"], "not_found")
        path, digest = desktop.export_review(win.db, win.case, win.data["run"]["id"], self.path / "report")
        self.assertEqual(report.verify(path, digest), digest)
        self.assertEqual(reanalyze.run(path, win.case)["findings"], 1)

    def test_copy_editor_saves_new_input_and_opens_guide(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QFileDialog, QTextBrowser, QPushButton
        dest = self.path / "New review Ω.json"
        observed = []

        def save():
            dialog = self.app.activeModalWidget()
            for btn in dialog.findChildren(QPushButton):
                if btn.text() == "Save and open":
                    btn.click()
                    return
            dialog.reject()

        def inspect():
            dialog = self.app.activeModalWidget()
            observed.append(dialog.findChild(QTextBrowser).toPlainText())
            dialog.accept()

        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(dest), "")), \
                patch.object(desktop, "information") as alert:
            QTimer.singleShot(0, save)
            self.window.edit()
            self.assertEqual(self.window.path, dest)
            self.assertEqual(self.window.case.raw, desktop.model.load(desktop.DEMO).raw)
            QTimer.singleShot(0, inspect)
            self.window.guide()
            self.assertIn("claims.events", observed[0])
            alert.assert_not_called()

    def test_reject_extra_export_entries(self):
        out, digest = desktop.export_review(self.window.db, self.window.case, None, self.path / "Review Ω")
        (out / "unexpected").mkdir()
        with self.assertRaises(ValueError):
            report.verify(out, digest)

    def test_open_export(self):
        with patch.object(os, "startfile", create=True) as startfile, patch("subprocess.Popen") as launch:
            self.window.open_report(self.path)
            if os.name == "nt":
                startfile.assert_called_once_with(str(self.path / "report.html"))
                launch.assert_not_called()
                self.assertEqual(desktop.store.default_dir(), Path(os.environ["LOCALAPPDATA"]) / "darkintel-review")
            else:
                self.assertEqual(launch.call_args.args[0], ["xdg-open", str(self.path / "report.html")])
