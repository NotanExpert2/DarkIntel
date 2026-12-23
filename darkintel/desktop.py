"""Native desktop review. Only a confirmed plan can reach a public source."""
import json
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog,
    QFileDialog, QFrame, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit,
    QProgressBar, QScrollArea, QTextBrowser, QWidget)

from . import VERSION, engine, model, reanalyze, report, store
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
PAGES = [("Overview", "overview"), ("Claim review", "fields"), ("Timeline", "events"),
         ("Public records", "sources"), ("Verify export", "verify")]
BLANK = {"case": {"id": "review", "title": "New review", "timezone": "UTC", "asks": []},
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
    path, sha = report.write(db, case, run_id, directory)
    report.verify(path, sha)
    return path, sha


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
    def __init__(self, directory=None):
        super().__init__()
        self.setWindowTitle("DarkIntel")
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
        side = box(rail, spacing=6, margin=17)
        brand = line(side, 3)
        mark = label("")
        mark.setPixmap(self.windowIcon().pixmap(44, 44))
        brand.addWidget(mark)
        brand.addWidget(label("DarkIntel", "brand"), 1)
        side.addSpacing(18)
        self.open_btn = button("  Open JSON", self.choose, "open", "open", INK)
        side.addWidget(self.open_btn)
        side.addSpacing(20)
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
        self.open_path(DEMO)

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
            information(self, "A check is still running", "Wait for the source responses to be saved before closing.")
            return
        self.db.close()
        super().closeEvent(event)

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open review", "", "Review JSON (*.json)")
        if path:
            self.open_path(Path(path))

    def open_path(self, path):
        try:
            case = model.load(path)
            last = store.latest_run(self.db, case.sha256)
            data = report.gather(self.db, case, last["id"] if last else None)
        except Exception as err:
            information(self, "Could not open review", err)
            return
        self.path, self.case, self.data = path, case, data
        self.selected = set()
        self.navigate(0)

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
        d = QDialog(self)
        d.setWindowTitle("New review" if fresh else "Edit a copy")
        d.resize(760, 640)
        col = box(d, margin=20)
        col.addWidget(label("New review" if fresh else "Edit a copy", "head"))
        col.addWidget(label("Paste or edit JSON here. Save to a new private file. The original stays unchanged.", "hint", True))
        editor = QPlainTextEdit()
        editor.setPlainText(json.dumps(BLANK if fresh else self.case.raw, indent=2, ensure_ascii=False))
        col.addWidget(editor, 1)

        def save():
            try:
                content = editor.toPlainText()
                case = model.parse(json.loads(content))
                report.gather(self.db, case, None)
                target, _ = QFileDialog.getSaveFileName(d, "Save new input", "review.json", "JSON (*.json)")
                if not target:
                    return
                path = Path(target)
                if path.suffix.lower() != ".json":
                    path = Path(target + ".json")
                with open(path, "x", encoding="utf-8", newline="", opener=lambda p, flags: os.open(p, flags, 0o600)) as handle:
                    handle.write(content)
                d.accept()
                self.open_path(path)
            except FileExistsError:
                information(d, "Choose a new name", "An existing file will never be overwritten.")
            except Exception as err:
                information(d, "Could not save input", err)

        row = line(col)
        row.addStretch()
        row.addWidget(button("Cancel", d.reject))
        row.addWidget(button("Save and open", save, "primary"))
        d.exec()

    def navigate(self, index):
        self.page = index
        self.tabs.button(index).setChecked(True)
        page = QWidget()
        layout = box(page, spacing=17, margin=28)
        top = line(layout)
        is_demo = self.path in (DEMO, PUBLIC)
        title = self.case.meta.get("title") or self.case.meta.get("id") or self.path.stem
        if self.path == DEMO:
            title = "The library kiosk"
        text = box(None, spacing=6)
        text.addWidget(label(("FICTIONAL DEMO" if is_demo else "LOCAL REVIEW") + "    /    " +
                             self.path.name.replace("\n", " ")[:36], "eyebrow"))
        text.addWidget(label(str(title)[:80] if not index else PAGES[index][0], "title", True))
        top.addLayout(text, 1)
        top.addWidget(button("Edit copy", self.edit, "", "edit"))
        top.addWidget(button("  Export report", self.export, "primary", "export", "white"))
        self.results = self.data["verdicts"]
        (self.overview, self.fields, self.events, self.sources, self.verify)[index](layout)
        self.scroll.setWidget(page)
        self.scroll.verticalScrollBar().setValue(0)

    def overview(self, layout):
        stats = line(layout)
        run = self.data["run"]
        counts = self.data["issue_counts"]
        for glyph, heading, num, color in [
                ("fields", "Claim fields", len(self.case.claims), TEAL),
                ("echo", "Repeated inputs", counts["echo"], "#366ca2"),
                ("events", "Reported hits", self.results["reported_hits"], "#366ca2"),
                ("notice", "Timing flags", counts["scope"], AMBER)]:
            card = panel(stats, 15, 1)
            head = line(card)
            head.addWidget(label(num, "number"))
            head.addStretch()
            symbol = label("")
            symbol.setPixmap(icon(glyph, color).pixmap(24, 24))
            head.addWidget(symbol)
            card.addWidget(label(heading, "hint"))
        if self.case.events:
            graph = panel(layout)
            row = line(graph)
            row.addWidget(label("Reported windows", "head"))
            row.addWidget(label(self.case.meta.get("timezone", "UTC"), "tag"))
            row.addStretch()
            row.addWidget(button("View timeline  →", lambda: self.navigate(2), "link"))
            graph.addWidget(Timeline(self.case))
            note = "Showing the first five windows. " if len(self.case.events) > 5 else ""
            graph.addWidget(label(note + "Counts come from the report. Overlapping windows alone do not prove double counting.", "hint", True))
        card = panel(layout)
        row = line(card)
        row.addWidget(label("Review findings", "head"))
        row.addStretch()
        row.addWidget(button("All fields  →", lambda: self.navigate(1), "link"))
        order = ["review", "scope", "echo", "gap", "unanchored", "consistent", "info"]
        for item in sorted(self.data["issues"], key=lambda i: order.index(i["kind"]))[:3]:
            row = line(card)
            tag = label(item["kind"].title(), "tag")
            if item["kind"] in ("scope", "gap", "review"):
                tag.setStyleSheet("color:#975211;background:#fff0dd")
            row.addWidget(tag)
            row.addWidget(label(item["text"], wrap=True), 1)
        if not self.data["issues"]:
            card.addWidget(label("No internal flags. Independent support still requires source records.", "hint"))
        bottom = line(layout)
        if run:
            status = f"Run {run['id']}   ·   {len(self.data['receipts'])} saved responses   ·   {run['started']}"
            if any(f["verdict"] == "error" or f["detail"].get("incomplete") for f in self.data["findings"]):
                status += "   ·   Incomplete coverage"
        else:
            status = "Local analysis only. No public source results for this file."
        bottom.addWidget(label(status, "hint", True), 1)
        bottom.addWidget(button("Public records  →", lambda: self.navigate(3), "link"))
        layout.addStretch()

    def fields(self, layout):
        layout.addWidget(label("Field comparisons", "head"))
        rows = []
        for c in self.results["claims"]:
            status = engine.VERDICTS[c["verdict"]]
            if c["incomplete"]:
                status += " · incomplete"
            rows.append((c["kind"], c["value"], c["person"] or "—", c["where"] or "—", status))
        layout.addWidget(grid(["Type", "Reported value", "Profile", "Source", "Review"], rows,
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
        card.addWidget(label("Select sources", "head"))
        card.addWidget(label("Only eligible homepage and public IP claims marked search=true can be sent. "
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
        self.run_btn = button("Review and send", self.send, "primary")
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
        self.navigate(3)
        self.status.setText(f"Run {rid} saved. Review the source results below.")
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())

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
        body.addWidget(label("Report saved and verified", "head"))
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
        actions.addWidget(button("Open report", lambda: self.open_report(out), "primary"))
        dlg.exec()

    def open_report(self, directory):
        if os.name == "nt":
            try:
                os.startfile(str((directory / "report.html").absolute()))
            except OSError as err:
                information(self, "Open report.html in your browser", err)
            return
        import subprocess
        env = dict(os.environ)
        if getattr(sys, "frozen", False):
            for key in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QML2_IMPORT_PATH"):
                env.pop(key, None)
            if "LD_LIBRARY_PATH_ORIG" in env:
                env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        try:
            subprocess.Popen(["xdg-open", str(directory / "report.html")], env=env, start_new_session=True)
        except OSError as err:
            information(self, "Open report.html in your browser", err)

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
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([sys.argv[0]])
    app.setApplicationName("DarkIntel")
    app.setDesktopFileName("darkintel")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    if "--self-test" in sys.argv[1:] or "--window-test" in sys.argv[1:]:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            assert "Original request" in (ROOT / "INPUTS.md").read_text(encoding="utf-8")
            window = Window(Path(tmp) / "db")
            window.show()
            for i in range(len(PAGES)):
                window.navigate(i)
                app.processEvents()
                assert not window.grab().isNull()
            assert window.data["issue_counts"]["scope"] == 2
            export_review(window.db, window.case, None, Path(tmp) / "export")
            window.open_path(PUBLIC)
            window.navigate(3)
            window.opts["crawl"].setChecked(True)
            assert len(window.plan["jobs"]) == 1
            window.close()
        if sys.stdout is not None:
            print("DarkIntel desktop self-test passed")
        return 0
    try:
        window = Window()
    except Exception as err:
        information(None, "DarkIntel could not start", err)
        return 1
    if len(sys.argv) > 1:
        window.open_path(Path(sys.argv[1]))
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
