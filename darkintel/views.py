"""Readable, filterable claim results for both desktop builds."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QDialog, QFrame, QLineEdit, QTableWidget, QHeaderView
from . import results
from .ui import label, button, box, line, grid, TEAL


def landing(owner, layout):
    layout.addStretch()
    layout.addWidget(label("DARKINTEL    /    REPORT REVIEW", "eyebrow"))
    layout.addWidget(label("What does the evidence support?", "hero", True))
    layout.addWidget(label("Open a report, confirm its claims and get a plain-language result for each one.", "sub", True))
    card = QFrame()
    card.setObjectName("drop")
    layout.addWidget(card)
    inner = box(card, 15, 32)
    def center(w):
        inner.addWidget(w, 0, Qt.AlignCenter)
    center(label("Drop a PDF or saved review here", "head"))
    center(label("Text PDFs and saved reviews  ·  Read locally", "hint"))
    center(button("  Choose a file", owner.choose, "primary", "open", "white"))
    options = line(layout)
    options.addWidget(button("  Enter claims by hand", lambda:owner.edit(True), "choice", "edit"), 1)
    options.addWidget(button("  Try the fictional demo", owner.demo, "choice", "demo"), 1)
    layout.addWidget(label("No upload. Public checks only run after you review and confirm the requests.", "hint", True))
    layout.addStretch()


def detail(owner, item, index):
    from .forms import scroll_panel
    d = QDialog(owner)
    d.resize(615, 435)
    d.setWindowTitle("Claim details")
    col = box(d, margin=20)
    area, contents = scroll_panel()
    col.addWidget(area)
    fg, bg = results.COLORS[item["status"]]
    tag = label(item["status"], "tag")
    tag.setStyleSheet(f"color:{fg};background:{bg}")
    contents.addWidget(tag, 0, Qt.AlignLeft)
    sections = [("",item["title"]), ("WHY", item["why"]), ("SOURCE", item["source"]),
                ("REPORT LOCATION", item["where"]), ("NEXT STEP", item["next"])]
    if item["receipts"]:
        sections.append(("SAVED RESPONSES", ", ".join("#"+str(i) for i in item["receipts"])))
    for head, value in sections:
        if value:
            if head:
                contents.addWidget(label(head, "eyebrow"))
            w = label(value, "" if head else "head", True)
            w.setTextInteractionFlags(Qt.TextSelectableByMouse)
            contents.addWidget(w)
    contents.addStretch()
    controls = line(col)
    controls.addWidget(button("Edit review at this entry", d.accept))
    controls.addStretch()
    controls.addWidget(button("Done", d.reject, "primary"))
    if d.exec():
        owner.build_review(owner.case.raw, focus=index)


def result_view(owner, layout):
    rows = owner.data["results"]
    if not rows:
        layout.addStretch()
        layout.addWidget(label("Original request saved", "head"))
        layout.addWidget(label("Open the report PDF and add its claims to this review, or enter them by hand.", "hint", True))
        layout.addWidget(button("Open report", owner.choose, "primary"))
        layout.addWidget(button("Enter claims by hand", owner.edit))
        layout.addStretch()
        return
    chips = line(layout, 10)
    active = [""]
    buttons = {}
    search = QLineEdit()
    search.setPlaceholderText("Find a claim, source or reason")
    search.setClearButtonEnabled(True)
    table = grid(["Result", "Claim", "Why"], [(r["status"], r["title"], r["why"] + "\n" + r["source"]) for r in rows],
                 [144, 0, 0], 210)
    table.setSelectionMode(QTableWidget.SingleSelection)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    table.verticalHeader().setMinimumSectionSize(61)
    table.setStyleSheet("QTableWidget::item {padding:9px} QTableWidget::item:selected {background:#deedf2}")
    table.setAlternatingRowColors(False)
    table.setAccessibleName("Claim results")
    for i, r in enumerate(rows):
        fg,bg = results.COLORS[r["status"]]
        item = table.item(i,0)
        f = item.font()
        f.setBold(True)
        item.setFont(f)
        item.setForeground(QColor(fg))
        item.setBackground(QColor(bg))
    note = label("", "hint", True)
    counter = label("", "hint")
    def apply():
        state = active[0]
        for name,b in buttons.items():
            fg,bg = results.COLORS[name]
            border = fg if name == state else bg
            b.setStyleSheet(f"QPushButton {{background:{bg};color:{fg};border:2px solid {border};"
                            f"padding:11px 3px;font-size:14px}} QPushButton:hover {{border-color:{fg}}}")
        note.setText(results.MEANINGS.get(state,"Choose a result above to filter. Double-click a claim to see its source and next step."))
        q = search.text().casefold().strip()
        n = 0
        for i,r in enumerate(rows):
            visible = (not state or state == r["status"]) and q in " ".join(str(r[k]) for k in ("title","why","source","where")).casefold()
            table.setRowHidden(i, not visible)
            n += visible
        table.clearSelection()
        counter.setText(f"{n} of {len(rows)} claims")
    def pick(name):
        active[0] = "" if active[0] == name else name
        apply()
    for state in results.COLORS:
        count = sum(r["status"] == state for r in rows)
        b = button(f"{count}   {state}", lambda k=state:pick(k))
        b.setToolTip(results.MEANINGS[state])
        chips.addWidget(b, 1)
        buttons[state] = b
    controls = line(layout)
    controls.addWidget(search,1)
    controls.addWidget(counter)
    controls.addWidget(button("Show all",lambda:(search.clear(),pick("")),"link"))
    layout.addWidget(note)
    table.cellActivated.connect(lambda i,j:detail(owner,rows[i],i))
    layout.addWidget(table,1)
    footer = line(layout)
    run = owner.data["run"]
    msg = "Local review" if not run else f"Run {run['id']}  ·  {len(owner.data['receipts'])} saved responses"
    if any(f["verdict"] == "error" or f["detail"].get("incomplete") for f in owner.data["findings"]):
        msg += "  ·  Partial coverage"
    footer.addWidget(label(msg, "hint", True),1)
    show = button("Details", lambda:detail(owner, rows[table.currentRow()], table.currentRow()))
    show.setEnabled(False)
    table.itemSelectionChanged.connect(lambda: show.setEnabled(bool(table.selectedItems())))
    footer.addWidget(show)
    footer.addWidget(button("Check public records  →", lambda:owner.navigate(3), "primary"))
    search.textChanged.connect(apply)
    apply()
