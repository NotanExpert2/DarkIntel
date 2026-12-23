"""Guided local review builder. Keep unedited fields and unrecognized metadata intact."""
from copy import deepcopy
from datetime import datetime
from ipaddress import ip_address
import json
import os
from pathlib import Path
import re
from zoneinfo import available_timezones

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QScrollArea,
    QTabWidget, QWidget)

from . import model, report, results
from .ui import box, button, label, line


def field(text="", example=""):
    w = QLineEdit()
    w.setPlaceholderText(example)
    w.setText(str(text) if text is not None else "")
    w.setClearButtonEnabled(True)
    return w


def form_on(layout):
    g = QFormLayout()
    g.setVerticalSpacing(11)
    g.setHorizontalSpacing(18)
    g.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    g.setRowWrapPolicy(QFormLayout.WrapLongRows)
    layout.addLayout(g)
    return g


def scroll_panel():
    area = QScrollArea()
    area.setWidgetResizable(True)
    w = QWidget()
    col = box(w, 12, 16)
    area.setWidget(w)
    return area, col


def warn(parent, message):
    w = QMessageBox(parent)
    w.setWindowTitle("Check this entry")
    w.setTextFormat(Qt.PlainText)
    w.setText(str(message))
    w.exec()


def put(d, name, value):
    if value == "" or value is None:
        d.pop(name, None)
    else:
        d[name] = value


def as_time(value):
    # Also accept common local US dates. Explicit offsets are preserved.
    text = value.strip()
    for fmt in ("%m/%d/%Y %I:%M %p", "%m/%d/%Y %H:%M", "%Y-%m-%d %I:%M %p"):
        try:
            return datetime.strptime(text, fmt).isoformat(timespec="minutes")
        except ValueError:
            pass
    return text.replace(" ", "T", 1)


def whole(text, name):
    if not re.fullmatch(r"[0-9]{1,12}", text.strip()):
        raise ValueError(f"Enter a whole number for {name}.")
    return int(text)


def describe(row):
    if "start" in row:
        return f"{row.get('start', '')}   →   {row.get('end', '')}"
    if "time" in row:
        return f"{row['time']}    ± {row.get('plus_minus_min', 0)} min    ·    {row.get('hits', 'Unknown')} hits"
    key = row.get("type") or ("mac" if "mac" in row else "address")
    v = row.get("value", row.get(key, ""))
    return f"{results.NAMES.get(key, key)}   ·   {v}" + ("    /    " + row["person"] if row.get("person") else "")


class Entry(QDialog):
    def __init__(self, parent, group, original):
        super().__init__(parent)
        self.group = group
        self.original = deepcopy(original)
        self.result_row = None
        self.setWindowTitle({"request":"Original information", "claim":"Report claim",
                            "event":"Reported event", "interval":"Requested time range"}[group])
        self.resize(660, 540 if group != "interval" else 300)
        outer = box(self, 10, 17)
        outer.addWidget(label(self.windowTitle(), "head"))
        area, col = scroll_panel()
        outer.addWidget(area, 1)
        g = form_on(col)
        self.form = g
        self.fields = {}
        d = self.original
        def add(name, title, hint="", default=""):
            w = field(d.get(name, default), hint)
            self.fields[name] = w
            g.addRow(title, w)
            return w
        if group == "interval":
            add("start", "From", "2025-07-18 09:00")
            add("end", "Through", "2025-07-18 17:00")
        elif group == "event":
            add("time", "Reported time", "2025-07-18 14:30 or 07/18/2025 2:30 PM")
            add("plus_minus_min", "Minutes either side", "0 for an exact time", 0)
            add("hits", "Reported hits", "Enter the total once")
            self.refs = QListWidget()
            self.refs.setMaximumHeight(122)
            links = d.get("profile", [])
            keys = {(r["type"], r["value"], r.get("person", "")) for r in links}
            options = list(links)
            for r in parent.draft["claims"]["identifiers"]:
                k = (r["type"], r["value"], r.get("person", ""))
                if k not in keys and k[0] != "statement":
                    options.append({key:r[key] for key in ("type","value","person") if key in r})
                    keys.add(k)
            for i, obj in enumerate(options):
                it = QListWidgetItem(describe(obj))
                it.setData(Qt.UserRole, obj)
                it.setCheckState(Qt.Checked if i < len(links) else Qt.Unchecked)
                self.refs.addItem(it)
            if options:
                g.addRow("Fields on this row", self.refs)
            else:
                g.addRow(label("You can add report fields first to link them to this event.", "hint", True))
        else:
            self.kind = QComboBox()
            for k, name in results.NAMES.items():
                self.kind.addItem(name, k)
            self.kind.setCurrentIndex(max(0, self.kind.findData(d.get("type", "statement"))))
            g.addRow("Field type", self.kind)
            add("value", "Reported value" if group == "claim" else "Supplied value", "Enter one value or write the claim")
            add("person", "Profile label", "Optional, e.g. P1")
            add("vendor", "Reported manufacturer")
            add("carrier", "Phone carrier")
            add("device", "Device model")
            add("ssid", "Network name")
            add("network_holder", "Registered organization")
            add("reported_ip", "Reported server IP")
            add("collection", "Crawl collection", "Optional, e.g. CC-MAIN-2023-50")
            add("timestamp", "Date or timestamp", "Optional, only if reported")
            self.allow = QCheckBox("Allow this public value in the lookup preview")
            self.allow.setChecked(d.get("search") is True)
            g.addRow("", self.allow)
            self.kind.currentIndexChanged.connect(self.show_fields)
            self.show_fields()
        if group != "interval":
            add("where", "Page or section", "Where did this appear?")
        if group in ("claim","event"):
            col.addSpacing(4)
            col.addWidget(label("Independent evidence  ·  optional", "head"))
            col.addWidget(label("Use a separate record you reviewed. Your assessment is labeled in the results.", "hint", True))
            a = d.get("assessment", {})
            self.finding = QComboBox()
            for title, value in [("No separate record", ""), ("Record supports this claim", "supports"),
                                 ("Record directly contradicts this claim", "contradicts")]:
                self.finding.addItem(title, value)
            self.finding.setCurrentIndex(max(0, self.finding.findData(a.get("finding", ""))))
            col.addWidget(self.finding)
            self.cite = field(a.get("cite", ""), "Source and page or record number")
            self.note = field(a.get("note", ""), "What does the independent record show?")
            self.same = QCheckBox("I checked that the source covers the same fact and time period.")
            for w in (self.cite, self.note, self.same):
                col.addWidget(w)
                w.setVisible(bool(a))
                self.finding.currentIndexChanged.connect(lambda i, w=w: w.setVisible(i > 0))
        col.addStretch()
        row = line(outer)
        row.addStretch()
        row.addWidget(button("Cancel", self.reject))
        row.addWidget(button("Save entry", self.submit, "primary"))

    def show_fields(self):
        k = self.kind.currentData()
        for name, kinds in {"vendor": ("mac","oui"), "carrier":("phone",), "device":("phone",),
                 "ssid":("mac",), "network_holder":("ip",), "reported_ip":("url",), "collection":("url",),
                 "timestamp":("phone","ip","url","mac")}.items():
            self.form.setRowVisible(self.fields[name], k in kinds)
        self.form.setRowVisible(self.allow, self.group == "claim" and k in ("url","ip"))
        self.fields["value"].setPlaceholderText({"url":"https://example.org/", "mac":"02:00:00:00:00:11",
            "email":"review@example.org", "ip":"192.0.2.55", "oui":"Six hexadecimal digits"}.get(k, "Enter the value or claim"))

    def submit(self):
        d = deepcopy(self.original)
        try:
            for name, w in self.fields.items():
                if not self.form.isRowVisible(w):
                    if self.group != "event":
                        d.pop(name, None)
                    continue
                txt = w.text().strip()
                if name in ("time", "start", "end"):
                    txt = as_time(txt)
                    model._dt(txt, self.parent().zone(), name)
                if name in ("hits", "plus_minus_min"):
                    txt = whole(txt, "hit count" if name == "hits" else "minutes")
                put(d, name, txt)
            if self.group == "interval":
                if model._dt(d["start"], self.parent().zone(), "start").timestamp() > model._dt(d["end"], self.parent().zone(), "end").timestamp():
                    raise ValueError("The start must come before the end.")
            elif self.group == "event":
                d["profile"] = [self.refs.item(i).data(Qt.UserRole) for i in range(self.refs.count())
                                if self.refs.item(i).checkState() == Qt.Checked]
            else:
                kind = d["type"] = self.kind.currentData()
                if not d.get("value"):
                    raise ValueError("Enter a value or claim.")
                if kind == "url":
                    if "://" not in d["value"]:
                        raise ValueError("Include http:// or https:// in the website address.")
                    if d.get("reported_ip"):
                        ip_address(d["reported_ip"])
                    if d.get("collection") and not re.fullmatch(r"CC-MAIN-20[0-9]{2}-[0-9]{2}", d["collection"]):
                        raise ValueError("Use a collection like CC-MAIN-2023-50.")
                if self.group == "claim" and kind in ("url","ip"):
                    d["search"] = self.allow.isChecked()
                elif kind not in ("mac","oui"):
                    d.pop("search", None)
                pid = d.get("person")
                sample = model.parse({"case": {}, "inputs": {}, "claims": {"identifiers":[d]},
                                      "people":[{"id":pid}] if pid else []})
                if d.get("search") and kind in ("ip", "url") and not sample.searchable():
                    raise ValueError("Only a public IP or a homepage without a path can be sent. Clear the lookup box to keep this entry local.")
            if self.group in ("claim","event"):
                if self.finding.currentData():
                    d["assessment"] = dict(finding=self.finding.currentData(), cite=self.cite.text().strip(),
                                           note=self.note.text().strip(), same_claim=self.same.isChecked())
                else:
                    d.pop("assessment", None)
                results.check_review(d)
        except (ValueError, TypeError) as e:
            warn(self, e)
            return
        self.result_row = d
        self.accept()


class Builder(QDialog):
    def __init__(self, owner, raw, imported=False):
        super().__init__(owner)
        self.draft = deepcopy(raw)
        self.path = None
        self.setWindowTitle("Review imported fields" if imported else "Review details")
        self.resize(835, min(710, self.screen().availableGeometry().height()-60))
        outer = box(self, margin=20)
        outer.addWidget(label(self.windowTitle(), "title"))
        outer.addWidget(label("Check each entry against the original. Only include the fields you need. Nothing is sent from this form.", "hint", True))
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        meta = self.draft["case"]
        c = self.draft["claims"]
        self.groups = {"interval":meta.setdefault("asks", []),
                       "request":self.draft["inputs"].setdefault("identifiers", []),
                       "claim":c.setdefault("identifiers", []), "event":c.setdefault("events", [])}
        # Present all identifier groups together without dropping their original attributes.
        for key, kind in (("devices", "mac"), ("markers", None), ("frequented", "address")):
            for entry in c.pop(key, []):
                self.groups["claim"].append(dict(entry, type=kind, value=entry[kind]) if kind else entry)
        self.lists = {}
        self.tab_names = ["Review details", "Original request", "Report claims", "Events"]
        details = [
          ("interval", "Requested time ranges are optional. Add them to check whether the reported events fit.", "Add time range"),
          ("request", "What did the requester already provide? Enter those values here so repeated inputs can be flagged.", "Add supplied field"),
          ("claim", "Enter each claim separately. Use Other claim for a sentence, or choose a field such as Website or Phone.", "Add claim"),
          ("event", "Enter each reported row once. Add its date, time, tolerance and count. Keep shared counts together.", "Add event")]
        for n, (group, hint, add) in enumerate(details):
            area, col = scroll_panel()
            self.tabs.addTab(area, self.tab_names[n])
            if n == 0:
                g = form_on(col)
                self.title = field(meta.get("title", ""), "Give your review a name")
                self.zone_box = QComboBox()
                self.zone_box.setEditable(True)
                self.zone_box.addItems(sorted(available_timezones()))
                self.zone_box.lineEdit().setPlaceholderText("Choose for times, e.g. America/Chicago")
                self.zone_box.setCurrentText(meta.get("timezone", ""))
                self.zone_box.completer().setCaseSensitivity(Qt.CaseInsensitive)
                self.zone_box.completer().setFilterMode(Qt.MatchContains)
                self.incident = field(meta.get("incident_time"), "Optional, e.g. 2025-07-18 14:30")
                self.created = field(meta.get("report", {}).get("created"), "Optional, YYYY-MM-DD")
                g.addRow("Review title", self.title)
                g.addRow("Local time zone", self.zone_box)
                g.addRow("Incident date and time", self.incident)
                g.addRow("Report date", self.created)
            col.addWidget(label(hint, "hint", True))
            row = line(col)
            row.addWidget(button("+  " + add, lambda k=group: self.modify(k, True), "primary"))
            row.addStretch()
            row.addWidget(button("Edit", lambda k=group: self.modify(k)))
            row.addWidget(button("Remove", lambda k=group: self.remove(k)))
            view = self.lists[group] = QListWidget()
            view.itemDoubleClicked.connect(lambda _, k=group: self.modify(k))
            view.setMinimumHeight(115)
            col.addWidget(view, 1)
            if n == 3:
                self.total = field(meta.get("row_sum"), "Optional, only if the report states the sum of these rows")
                self.all_rows = QCheckBox("I included all rows behind this sum. It is not a count of unique events.")
                self.all_rows.setChecked(meta.get("all_rows") is True)
                col.addWidget(label("Stated sum of the reported counts", "head"))
                col.addWidget(self.total)
                col.addWidget(self.all_rows)
        self.total.textEdited.connect(lambda: self.all_rows.setChecked(False))
        self.refresh()
        if imported:
            if not (self.groups["event"] and not self.zone_box.currentText().strip()):
                self.tabs.setCurrentIndex(1 if imported == "request" else 2)
            else:
                self.zone_box.setFocus()
                self.zone_box.lineEdit().setPlaceholderText("Required for imported events. Type a city or zone.")
        controls = line(outer)
        controls.addWidget(button("Cancel", self.reject))
        controls.addStretch()
        self.next_btn = button("Next  →", self.advance)
        self.tabs.currentChanged.connect(lambda n: self.next_btn.setVisible(n < 3))
        controls.addWidget(self.next_btn)
        controls.addWidget(button("Save and open", self.save, "primary"))

    def focus_result(self, index, nclaims):
        if index < nclaims and index < len(self.groups["claim"]):
            self.tabs.setCurrentIndex(2)
            self.lists["claim"].setCurrentRow(index)
            self.lists["claim"].setFocus()
        else:
            self.tabs.setCurrentIndex(3)
            if index >= nclaims + len(self.groups["event"]):
                self.total.setFocus()
            elif index >= nclaims:
                self.lists["event"].setCurrentRow(index - nclaims)
                self.lists["event"].setFocus()

    def zone(self):
        name = self.zone_box.currentText().strip()
        if not name:
            raise ValueError("Choose the time zone on the Review details tab before entering dates and times.")
        return model.parse({"case":{"timezone":name},"inputs":{},"claims":{}}).tz

    def advance(self):
        self.tabs.setCurrentIndex(min(3, self.tabs.currentIndex()+1))

    def refresh(self):
        for i,(k, rows) in enumerate(self.groups.items()):
            view = self.lists[k]
            view.clear()
            for r in rows:
                text = describe(r)
                if r.get("where"):
                    text += "    ·    " + str(r["where"])
                if r.get("assessment"):
                    text += "    ·    Reviewer evidence"
                view.addItem(text)
            self.tabs.setTabText(i, self.tab_names[i] + (f"  ({len(rows)})" if i else ""))
            if rows:
                view.setCurrentRow(0)

    def modify(self, group, new=False):
        pos = self.lists[group].currentRow()
        if pos < 0 and not new:
            return
        rows = self.groups[group]
        if group in ("interval","event") and not self.zone_box.currentText().strip():
            self.tabs.setCurrentIndex(0)
            self.zone_box.setFocus()
            warn(self, "Choose the local time zone first, then add the time.")
            return
        dlg = Entry(self, group, {} if new else rows[pos])
        if dlg.exec():
            if new:
                rows.append(dlg.result_row)
                pos = len(rows)-1
            else:
                rows[pos] = dlg.result_row
            if group == "event":
                self.all_rows.setChecked(False)
            self.refresh()
            self.lists[group].setCurrentRow(pos)

    def remove(self, group):
        index = self.lists[group].currentRow()
        if index < 0:
            return
        if QMessageBox.question(self, "Remove entry?", "Remove the selected entry from this copy? Linked event rows are kept separately.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.groups[group].pop(index)
            if group == "event":
                self.all_rows.setChecked(False)
            self.refresh()

    def build(self):
        raw = deepcopy(self.draft)
        meta = raw["case"]
        if self.zone_box.currentText().strip() or self.groups["interval"] or self.groups["event"] or self.incident.text().strip():
            meta["timezone"] = self.zone().key
        put(meta, "title", self.title.text().strip())
        put(meta, "incident_time", as_time(self.incident.text()))
        date = self.created.text().strip()
        if date:
            datetime.strptime(date, "%Y-%m-%d")
            meta.setdefault("report", {})["created"] = date
        elif "report" in meta:
            meta["report"].pop("created", None)
        if self.total.text().strip():
            meta["row_sum"] = whole(self.total.text(), "total")
            meta["all_rows"] = self.all_rows.isChecked()
        else:
            meta.pop("row_sum", None)
            meta.pop("all_rows", None)
        known = {p["id"] for p in raw.get("people", [])}
        for r in self.groups["claim"] + self.groups["request"]:
            pid = r.get("person")
            if pid and pid not in known:
                raw.setdefault("people", []).append({"id":pid, "label":pid})
                known.add(pid)
        report.gather(self.parent().db, model.parse(raw), None)
        if not any(self.groups[k] for k in ("claim","event","request")):
            raise ValueError("Add an original field, report claim or event before saving.")
        return raw

    def save(self):
        try:
            raw = self.build()
            filename, _ = QFileDialog.getSaveFileName(self, "Save a new local review", "review.json", "DarkIntel review (*.json)")
            if not filename:
                return
            dest = Path(filename if filename.lower().endswith(".json") else filename + ".json")
            with open(dest, "x", encoding="utf-8", newline="", opener=lambda p, flags:os.open(p, flags, 0o600)) as f:
                json.dump(raw, f, ensure_ascii=False, indent=2)
                f.write("\n")
            self.path = dest
            self.accept()
        except FileExistsError:
            warn(self, "Choose a different file name to preserve the original.")
        except Exception as err:
            warn(self, err)


class ImportReview(QDialog):
    """Suggestions are local by default. A separate preview precedes any public check."""
    def __init__(self, parent, suggestions, empty):
        super().__init__(parent)
        self.setWindowTitle("Check PDF suggestions")
        self.resize(830, min(665, self.screen().availableGeometry().height()-60))
        self.suggestions = suggestions
        outer = box(self, margin=20)
        outer.addWidget(label(f"{len(suggestions)} possible entries", "title"))
        outer.addWidget(label("Select entries that belong in this review. The app may miss fields or pick up unrelated text. "
                              "Check dates against the PDF. Slash dates use month/day/year. Everything stays local.", "hint", True))
        if empty:
            outer.addWidget(label(f"Pages without readable text ({len(empty)}). Enter those claims manually. "
                                  + ", ".join(map(str, empty[:20])), "hint", True))
        self.role = QComboBox()
        self.role.addItems(["Vendor report", "Original request"])
        outer.addWidget(self.role)
        row = line(outer)
        self.count = label("", "head")
        row.addWidget(self.count)
        row.addStretch()
        row.addWidget(button("Select all", lambda: self.select(True)))
        row.addWidget(button("Clear", lambda: self.select(False)))
        self.view = QListWidget()
        outer.addWidget(self.view, 1)
        for row, _ in suggestions:
            entry = QListWidgetItem(row["where"] + "    ·    " + describe(row))
            entry.setCheckState(Qt.Unchecked)
            self.view.addItem(entry)
        outer.addWidget(label("Source excerpt", "hint"))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(78)
        outer.addWidget(self.preview)
        self.view.currentRowChanged.connect(lambda i: self.preview.setPlainText(suggestions[i][1] if i >= 0 else ""))
        self.view.setCurrentRow(0)
        self.allow = QCheckBox("Include eligible public homepages and IPs in the lookup preview. Sending requires confirmation.")
        outer.addWidget(self.allow)
        controls = line(outer)
        controls.addWidget(button("Cancel", self.reject))
        controls.addStretch()
        self.add = button("Continue to review", self.accept, "primary")
        controls.addWidget(self.add)
        self.view.itemChanged.connect(self.update_count)
        self.role.currentIndexChanged.connect(self.update_count)
        self.update_count()

    def chosen(self):
        return [r for i, (r, _) in enumerate(self.suggestions) if self.view.item(i).checkState() == Qt.Checked
                and (not self.role.currentIndex() or "time" not in r)]

    def update_count(self):
        n = len(self.chosen())
        self.allow.setVisible(not self.role.currentIndex() and any(r.get("type") in ("ip","url") for r,_ in self.suggestions))
        self.count.setText(f"{n} selected" + ("   ·   Event rows excluded" if self.role.currentIndex() else ""))
        self.add.setEnabled(n > 0)

    def select(self, value):
        self.view.blockSignals(True)
        for i in range(self.view.count()):
            self.view.item(i).setCheckState(Qt.Checked if value else Qt.Unchecked)
        self.view.blockSignals(False)
        self.update_count()

    def apply(self, draft, digest):
        inputs = self.role.currentIndex() == 1
        draft["case"].setdefault("documents", []).append({"role":"request" if inputs else "report", "sha256":digest})
        for r in deepcopy(self.chosen()):
            if not inputs and self.allow.isChecked() and r.get("type") in ("ip","url"):
                try:
                    sample = model.parse({"case":{}, "inputs":{}, "claims":{"identifiers":[dict(r, search=True)]}})
                    if sample.searchable():
                        r["search"] = True
                except model.CaseError:
                    pass
            if "time" in r:
                draft["claims"].setdefault("events", []).append(r)
                draft["case"]["all_rows"] = False
            else:
                draft["inputs" if inputs else "claims"].setdefault("identifiers", []).append(r)
