"""Native desktop review. Only a confirmed plan can reach a public source."""
from copy import deepcopy
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog,
    QFileDialog, QFrame, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QProgressDialog, QScrollArea, QTextBrowser, QWidget)

from . import VERSION, engine, forms, model, pdfio, reanalyze, report, store, views
from .ui import (AMBER, INK, LOGO, ROOT, STYLE, TEAL, Timeline, box, button,
                 grid, icon, label, line, panel)

DEMO = ROOT / "examples" / "demo.json"
PUBLIC = ROOT / "examples" / "public.json"
SOURCES = {
    "archive": ("Wayback Machine", "Homepage and UTC year range to web.archive.org. Up to ten index pages."),
    "crawl": ("Common Crawl", "Homepage and collection to index.commoncrawl.org. Up to four records from data.commoncrawl.org."),
    "ipreg": ("IP registration", "Public IP to rdap.org and possibly one regional registry. Current range only."),
    "bssid": ("Hardware prefixes", "Fixed list from standards-oui.ieee.org. Device identifiers stay local."),
}
PAGES = [("Results", "overview"), ("Source details", "fields"), ("Timeline", "events"),
         ("Public records", "sources"), ("Verify export", "verify")]
BLANK = {"case": {"id": "review", "title": "New review", "asks": []},
         "people": [], "inputs": {"identifiers": []},
         "claims": {"identifiers": [], "markers": [], "events": []}}


def information(owner, title, body, confirm=False):
    dlg = QMessageBox(owner)
    dlg.setWindowTitle("DarkIntel")
    dlg.setTextFormat(Qt.PlainText)
    dlg.setText(title)
    dlg.setInformativeText(str(body))
    if confirm:
        yes = dlg.addButton("Send requests", QMessageBox.AcceptRole)
        no = dlg.addButton(QMessageBox.Cancel)
        dlg.setDefaultButton(no)
        dlg.exec()
        return dlg.clickedButton() == yes
    dlg.exec()


def export_review(db, case, run_id, directory):
    path, sha = report.write(db, case, run_id, directory, pdfio.summary)
    report.verify(path, sha)
    return path, sha


class ReadPDF(QThread):
    done = Signal(object, str)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            output = pdfio.extract(self.path)
        except Exception as err:
            self.done.emit(None, str(err)[:330])
        else:
            self.done.emit(output, "")


class Run(QThread):
    update = Signal(str)
    done = Signal(int, str)

    def __init__(self, case, plan, cfg, directory):
        super().__init__()
        self.args = case, plan, cfg, directory

    def run(self):
        case, plan, cfg, directory = self.args
        try:
            db = store.open_store(directory)
            try:
                rid = engine.execute(db, case, plan, cfg, progress=self.update.emit)
            finally:
                db.close()
            self.done.emit(rid, "")
        except Exception as err:
            self.done.emit(0, str(err))


class Window(QMainWindow):
    def __init__(self, directory=None, home=False):
        super().__init__()
        self.setWindowTitle("DarkIntel")
        self.setAcceptDrops(True)
        self.setWindowIcon(QIcon(str(LOGO)))
        screen = self.screen().availableGeometry()
        self.resize(min(1150, screen.width() - 40), min(810, screen.height() - 65))
        self.setMinimumSize(890, 610)
        self.directory = directory or store.default_dir()
        self.db = store.open_store(self.directory)
        self.worker = None
        self.page = 0
        shell = QWidget()
        shell.setObjectName("shell")
        self.setCentralWidget(shell)
        split = box(shell, horizontal=True, spacing=0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(218)
        split.addWidget(rail)
        side = box(rail, spacing=3, margin=15)
        brand = line(side, 3)
        mark = label("")
        mark.setPixmap(self.windowIcon().pixmap(44, 44))
        brand.addWidget(mark)
        brand.addWidget(label("DarkIntel", "brand"), 1)
        side.addSpacing(10)
        self.open_btn = button("  Open file", self.choose, "open", "open", INK)
        side.addWidget(self.open_btn)
        side.addSpacing(14)
        side.addWidget(label("  REVIEW", "railHeading"))
        side.addSpacing(3)
        self.tabs = QButtonGroup(self)
        for n, (name, glyph) in enumerate(PAGES):
            b = button("   " + name, lambda i=n: self.navigate(i), "nav", glyph, "#bfd1db")
            b.setCheckable(True)
            self.tabs.addButton(b, n)
            side.addWidget(b)
        side.addStretch()
        side.addWidget(label("  WORKSPACE", "railHeading"))
        self.actions = [self.open_btn]
        for text, glyph, callback in [
                ("Input guide", "fields", self.guide),
                ("New review", "edit", lambda: self.edit(True)),
                ("Library demo", "demo", lambda: self.open_path(DEMO)),
                ("Archive demo", "sources", lambda: self.open_path(PUBLIC))]:
            action = button("   " + text, callback, "nav", glyph, "#bfd1db")
            self.actions.append(action)
            side.addWidget(action)
        side.addSpacing(9)
        side.addWidget(label(f"   DarkIntel   /   {VERSION}", "railText"))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        split.addWidget(self.scroll, 1)
        self.home() if home else self.open_path(DEMO)

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
            information(self, "A check is still running", "Wait for the source responses to be saved before closing.")
            return
        self.db.close()
        super().closeEvent(event)

    def home(self):
        self.path = None
        self.case = self.data = None
        self.tabs.setExclusive(False)
        for b in self.tabs.buttons():
            b.setChecked(False)
            b.setEnabled(False)
        self.tabs.setExclusive(True)
        page = QWidget()
        layout = box(page, spacing=20, margin=42)
        views.landing(self, layout)
        self.scroll.setWidget(page)

    def demo(self):
        self.open_path(DEMO)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a report or review", "", "Reports and reviews (*.pdf *.json *.PDF *.JSON)")
        if path:
            self.open_path(Path(path))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if (not self.worker and len(urls) == 1 and urls[0].isLocalFile()
                and Path(urls[0].toLocalFile()).suffix.lower() in (".pdf", ".json")):
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if not self.worker and len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()
            self.open_path(Path(urls[0].toLocalFile()))

    def open_path(self, path):
        if self.worker:
            return
        if path.suffix.lower() == ".pdf":
            self.read_pdf(path)
            return
        try:
            case = model.load(path)
            last = store.latest_run(self.db, case.sha256)
            data = report.gather(self.db, case,last["id"] if last else None)
        except Exception as err:
            information(self, "Could not open review", err)
            return
        self.path, self.case, self.data = path, case, data
        for b in self.tabs.buttons():
            b.setEnabled(True)
        self.selected = set()
        self.navigate(0)

    def read_pdf(self, path):
        self.reading = QProgressDialog("Reading text locally…", "", 0, 0, self)
        self.reading.setWindowTitle("Import PDF")
        self.reading.setWindowModality(Qt.WindowModal)
        self.reading.setCancelButton(None)
        self.reading.setMinimumDuration(0)
        self.reading.show()
        self.worker = ReadPDF(path)
        self.worker.done.connect(self.pdf_done)
        self.worker.start()

    def pdf_done(self, output, error):
        self.worker.wait()
        self.worker = None
        self.reading.close()
        if error:
            information(self, "Could not read this PDF", error + " You can still use New review.")
            return
        entries, empty, digest = output
        if not entries:
            information(self, "No recognizable entries", "Scans and unusual layouts need manual entry. The original file has not been changed.")
            self.edit(True)
            return
        dialog = forms.ImportReview(self, entries, empty)
        if not dialog.exec():
            return
        merge = False
        if self.path and self.path not in (DEMO, PUBLIC):
            choice = QMessageBox.question(self, "Add to this review?", "Add these fields to a copy of your open review? Choose No to start separately.",
                                          QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.No)
            if choice == QMessageBox.Cancel:
                return
            merge = choice == QMessageBox.Yes
        raw = deepcopy(self.case.raw if merge else BLANK)
        dialog.apply(raw,digest)
        self.build_review(raw, "request" if dialog.role.currentIndex() else "report")

    def guide(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("DarkIntel · Input guide")
        dlg.resize(775, 650)
        col = box(dlg, margin=18)
        viewer = QTextBrowser()
        viewer.setOpenLinks(False)
        viewer.document().setDocumentMargin(18)
        viewer.setMarkdown((ROOT / "INPUTS.md").read_text(encoding="utf-8"))
        col.addWidget(viewer)
        col.addWidget(button("Done", dlg.accept, "primary"))
        dlg.exec()

    def edit(self, fresh=False):
        self.build_review(BLANK if fresh or not self.case else self.case.raw)

    def build_review(self, raw, imported=False, focus=None):
        dialog = forms.Builder(self, raw, imported)
        if focus is not None:
            dialog.focus_result(focus, len(self.case.claims))
        if dialog.exec() and dialog.path:
            self.open_path(dialog.path)

    def navigate(self, index):
        self.page = index
        self.tabs.button(index).setChecked(True)
        page = QWidget()
        layout = box(page, spacing=13, margin=24)
        top = line(layout)
        is_demo = self.path in (DEMO, PUBLIC)
        title = self.case.meta.get("title") or self.case.meta.get("id") or self.path.stem
        if self.path == DEMO:
            title = "The library kiosk"
        text = box(None, spacing=6)
        text.addWidget(label(("FICTIONAL DEMO" if is_demo or self.case.meta.get("fictional") else "LOCAL REVIEW") + "    /    " +
                             self.path.name.replace("\n", " ")[:36], "eyebrow"))
        text.addWidget(label(str(title)[:80] if not index else PAGES[index][0], "title", True))
        top.addLayout(text, 1)
        top.addWidget(button("Edit review", self.edit, "", "edit"))
        top.addWidget(button("  Export PDF", self.export, "primary", "export", "white"))
        self.results = self.data["verdicts"]
        (self.overview, self.fields, self.events, self.sources, self.verify)[index](layout)
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(0)

    def overview(self, layout):
        views.result_view(self, layout)

    def fields(self, layout):
        layout.addWidget(label("Field comparisons", "head"))
        rows = []
        for c, outcome in zip(self.results["claims"], self.data["results"]):
            status = outcome["status"]
            if c["incomplete"]:
                status += " · incomplete"
            rows.append((c["kind"], c["value"], c["person"] or "—", c["where"] or "—", status))
        layout.addWidget(grid(["Type", "Reported value", "Profile", "Source", "Result"], rows,
                              [100, 0, 130, 120, 165], 180), 1)
        layout.addWidget(label("All internal findings", "head"))
        layout.addWidget(grid(["Check", "Observation", "Source"],
                              [(i["kind"], i["text"], i["where"]) for i in self.data["issues"]], [130, 0, 135], 185), 1)

    def events(self, layout):
        if self.case.events:
            card = panel(layout)
            card.addWidget(label("Local time  ·  " + self.case.meta.get("timezone", "UTC") +
                                 ("  ·  First five windows" if len(self.case.events) > 5 else ""), "head"))
            card.addWidget(Timeline(self.case))
            rows = [(e["id"], e["start"] + "\n" + e["end"], e["utc_centre"], e["hits"], e["where"])
                    for e in self.results["events"]]
            layout.addWidget(grid(["ID", "Start and end", "UTC center", "Hits", "Source"], rows,
                                  [55, 0, 0, 60, 125], 180), 1)
        else:
            layout.addWidget(label("This review contains no reported event windows.", "hint"))
        layout.addWidget(label(engine.LOCATION_EVENT_NOTE, "hint", True))
        if not self.case.events:
            layout.addStretch()

    def sources(self, layout):
        card = panel(layout, 16)
        heading = line(card)
        heading.addWidget(label("Choose public sources", "head"))
        heading.addStretch()
        heading.addWidget(button("Use available checks", self.available, "link"))
        card.addWidget(label("Only approved websites and public IPs can be sent. "
                             "Direct requests may be logged. Use the Archive demo for a sample query.", "hint", True))
        self.opts = {}
        for name, (title, description) in SOURCES.items():
            row = line(card)
            opt = QCheckBox(title)
            opt.setMinimumWidth(188)
            opt.setChecked(name in self.selected)
            self.opts[name] = opt
            row.addWidget(opt)
            row.addWidget(label(description, "hint", True), 1)
            opt.toggled.connect(self.preview)
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setMinimumHeight(105)
        layout.addWidget(label("Outgoing requests", "head"))
        layout.addWidget(self.preview_text, 1)
        self.run_btn = button("Confirm checks", self.send, "primary")
        row = line(layout)
        self.status = label("", "hint", True)
        row.addWidget(self.status, 1)
        row.addWidget(self.run_btn)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.preview()
        if self.data["run"]:
            layout.addWidget(label(f"Results from run {self.data['run']['id']}", "head"))
            rows = [(f["probe"], f["verdict"] + (" · partial" if f["detail"].get("incomplete") else ""), f["summary"])
                    for f in self.data["findings"]]
            layout.addWidget(grid(["Source", "Result", "Finding"], rows, [108, 166, 0], 140), 1)

    def available(self):
        for name, opt in self.opts.items():
            try:
                applicable = engine.plan(self.case, self.cfg, {name})["jobs"]
            except ValueError as err:
                information(self, "Review this field", err)
                return
            opt.setChecked(bool(applicable))
        if not self.selected:
            self.preview_text.setPlainText("No eligible lookups. Edit the review to allow a public website or IP, or add a device prefix.")

    def preview(self):
        self.selected = {name for name, opt in self.opts.items() if opt.isChecked()}
        self.cfg = engine.config_from_env(os.environ)
        self.plan = None
        self.run_btn.setEnabled(False)
        try:
            self.plan = engine.plan(self.case, self.cfg, self.selected)
        except ValueError as err:
            self.status.setText("Check the source fields.")
            self.preview_text.setPlainText(str(err))
            return
        jobs = self.plan["jobs"]
        self.run_btn.setEnabled(bool(jobs))
        self.status.setText(f"{len(jobs)} initial requests  ·  Preview only" if len(jobs) != 1 else "1 initial request  ·  Preview only")
        lines = [f"{j.probe}  ·  GET {j.url}\n{j.note}" for j in jobs]
        lines.extend(self.plan["skipped"].values())
        if not lines:
            lines.append("No eligible fields for this selection." if self.selected else "Select a source to preview its requests.")
        self.preview_text.setPlainText("\n\n".join(lines))

    def send(self):
        if not self.plan or not self.plan["jobs"] or self.worker:
            return
        summary = "\n".join(f"{k} → {', '.join(v)}" for k, v in engine.outbound(self.case, self.plan).items())
        if not summary:
            summary = "Fixed IEEE registry download. No device identifiers will be sent."
        if not information(self, "Send the previewed requests and listed follow-ups?",
                           summary + "\n\nServices can record your IP and query. Your latest run will be used for the next export.", True):
            return
        self.scroll.widget().setDisabled(True)
        for w in self.tabs.buttons() + self.actions:
            w.setEnabled(False)
        self.progress.show()
        self.status.setText("Waiting for source responses…")
        self.worker = Run(self.case, self.plan, self.cfg, self.directory)
        self.worker.update.connect(self.status.setText)
        self.worker.done.connect(self.finished)
        self.worker.start()

    def finished(self, rid, error):
        self.worker.wait()
        self.worker = None
        self.scroll.widget().setEnabled(True)
        for w in self.tabs.buttons() + self.actions:
            w.setEnabled(True)
        if error:
            self.progress.hide()
            self.status.setText("Source run interrupted.")
            information(self, "Could not complete the run", error)
            return
        self.data = report.gather(self.db, self.case, rid)
        self.navigate(0)

    def export(self):
        dest = QFileDialog.getExistingDirectory(self, "Select a parent folder for the private export")
        if not dest:
            return
        from datetime import datetime
        folder = Path(dest) / datetime.now().strftime("DarkIntel-%Y%m%d-%H%M%S-%f")
        try:
            run = self.data["run"]
            out, sha = export_review(self.db, self.case, run["id"] if run else None, folder)
        except Exception as err:
            information(self, "Could not export", err)
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Export verified")
        dlg.resize(610, 265)
        body = box(dlg, margin=22)
        body.addWidget(label("PDF and evidence saved", "head"))
        body.addWidget(label("Keep this folder private. Save the manifest digest separately for later verification.", "hint", True))
        path = label(out, wrap=True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.addWidget(path)
        body.addWidget(label("Manifest SHA-256", "hint"))
        digest = QLineEdit(sha)
        digest.setReadOnly(True)
        body.addWidget(digest)
        actions = line(body)
        actions.addWidget(button("Copy digest", lambda: QApplication.clipboard().setText(sha)))
        actions.addStretch()
        actions.addWidget(button("Done", dlg.accept))
        actions.addWidget(button("Open details", lambda: self.open_report(out)))
        actions.addWidget(button("Open PDF", lambda: self.open_report(out, "Summary.pdf"), "primary"))
        dlg.exec()

    def open_report(self, directory, filename="report.html"):
        if os.name == "nt":
            try:
                os.startfile(str((directory / filename).absolute()))
            except OSError as err:
                information(self, f"Open {filename} in the export folder", err)
            return
        import subprocess
        env = dict(os.environ)
        if getattr(sys, "frozen", False):
            for key in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH"):
                env.pop(key, None)
            if "LD_LIBRARY_PATH_ORIG" in env:
                env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        try:
            subprocess.Popen(["xdg-open", str(directory / filename)], env=env, start_new_session=True)
        except OSError as err:
            information(self, f"Open {filename} in the export folder", err)

    def verify(self, layout):
        card = panel(layout)
        card.addWidget(label("Check an exported folder", "head"))
        card.addWidget(label("Choose the directory containing report.json, report.html, manifest.txt and receipts. "
                             "Without a separately saved digest this checks internal consistency only.", "hint", True))
        digest = QLineEdit()
        digest.setPlaceholderText("Optional saved SHA-256 digest")
        card.addWidget(digest)
        replay = QCheckBox("Replay saved public responses with the currently loaded input")
        card.addWidget(replay)
        card.addWidget(label("Replay requires the original unchanged JSON and a completed source run.", "hint", True))
        out = label("", wrap=True)
        out.setTextInteractionFlags(Qt.TextSelectableByMouse)

        def check():
            directory = QFileDialog.getExistingDirectory(self, "Choose a DarkIntel export")
            if not directory:
                return
            try:
                expected = digest.text().strip().lower() or None
                actual = report.verify(directory, expected)
                msg = "Saved digest matches." if expected else "Internal consistency verified."
                if replay.isChecked():
                    result = reanalyze.run(directory, self.case)
                    msg += f" Replayed {result['findings']} source findings from {result['receipts']} responses."
                    if result["unchecked"]:
                        msg += " Unchecked fields include " + ", ".join(result["unchecked"])
                out.setText(f"{msg}\n{actual}")
            except Exception as err:
                out.setText("Verification failed. " + str(err))

        card.addWidget(button("Choose folder and verify", check, "primary"))
        card.addWidget(out)
        layout.addStretch()


def main():
    if "--self-test" in sys.argv[1:]:
        os.environ["QT_QPA_PLATFORM"] = "windows" if os.name == "nt" else "offscreen"
    app = QApplication([sys.argv[0]])
    app.setApplicationName("DarkIntel")
    app.setDesktopFileName("darkintel")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    if "--self-test" in sys.argv[1:] or "--window-test" in sys.argv[1:]:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            assert "Original request" in (ROOT / "INPUTS.md").read_text(encoding="utf-8")
            window = Window(Path(tmp) / "db", home=True)
            window.show()
            app.processEvents()
            assert window.case is None and not window.grab().isNull()
            window.demo()
            window.show()
            for i in range(len(PAGES)):
                window.navigate(i)
                app.processEvents()
                assert not window.grab().isNull()
            assert window.data["issue_counts"]["scope"] == 2
            export_review(window.db, window.case, None, Path(tmp) / "export")
            from pypdf import PdfReader
            output = Path(tmp) / "export" / "Summary.pdf"
            assert PdfReader(str(output), strict=True).metadata.title == "Claim results"
            assert pdfio.extract(output)[0]
            assert {r["status"] for r in window.data["results"]} == set(views.results.COLORS)
            window.open_path(PUBLIC)
            window.navigate(3)
            window.opts["crawl"].setChecked(True)
            assert len(window.plan["jobs"]) == 1
            window.close()
        if sys.stdout is not None:
            print("DarkIntel desktop self-test passed")
        return 0
    try:
        window = Window(home=True)
    except Exception as err:
        information(None, "DarkIntel could not start", err)
        return 1
    window.show()
    if len(sys.argv) > 1:
        window.open_path(Path(sys.argv[1]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
