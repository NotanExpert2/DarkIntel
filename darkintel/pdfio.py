"""Local text PDF import and a printable, claim-by-claim summary."""
from datetime import datetime
from hashlib import sha256
import io
from ipaddress import ip_address
import re
from urllib.parse import urlsplit

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QPageSize, QPainter, QPdfWriter,
                           QTextLayout, QTextOption)
from . import results

PATTERN = re.compile(
    r"(?P<url>https?://[^\s<>\[\]\"']+)"
    r"|(?P<email>[a-z0-9._+%-]+@[a-z0-9.-]+\.[a-z]{2,63}\b)"
    r"|(?P<mac>\b(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}\b)"
    r"|(?P<ip>\b(?:\d{1,3}\.){3}\d{1,3}\b)"
    r"|(?P<phone>(?<!\d)(?:\+1[ .-]?)?(?:\(\d{3}\) *|\d{3}[ .-])\d{3}[ .-]\d{4}(?!\d))",
    re.I)
EVENT = re.compile(
    r"\b(\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{4})[T ]+(\d{1,2}:\d\d(?::\d\d)?)"
    r"\s*\(?\s*(?:±|\+\s*/?\s*-)\s*(\d{1,4})\s*min(?:ute)?s?\)?"
    r"\s*(?:local time\s*)?(?:total of\s+|hits?\s*[:=]?\s*)?(\d+)\b", re.I)


def candidates(text, page):
    """Only suggest exact fields. Leave associations and permission to the reviewer."""
    seen = set()
    for line in text.splitlines():
        line = " ".join(line.split())
        if len(line) > 6000:
            continue
        for match in PATTERN.finditer(line):
            kind = match.lastgroup
            value = match[0].rstrip("),.;")
            if kind == "ip":
                try:
                    ip_address(value)
                except ValueError:
                    continue
            if kind == "url":
                try:
                    url = urlsplit(value)
                    if not url.hostname or url.username is not None or url.port or url.path not in ("", "/") or url.query or url.fragment:
                        continue
                except ValueError:
                    continue
            if (kind, value) in seen:
                continue
            seen.add((kind, value))
            yield dict(type=kind, value=value, where=f"Page {page}"), line[:200]
        for m in EVENT.finditer(line):
            date, clock, margin, count = m.groups()
            try:
                fmt = "%m/%d/%Y" if "/" in date else "%Y-%m-%d"
                d = datetime.strptime(date + " " + clock, fmt + (" %H:%M:%S" if clock.count(":") == 2 else " %H:%M"))
                yield dict(time=d.isoformat(), plus_minus_min=int(margin), hits=int(count), where=f"Page {page}"), line[:200]
            except ValueError:
                continue


def extract(path):
    from pypdf import PdfReader
    if path.stat().st_size > 32 * 1024**2:
        raise ValueError("Choose a PDF under 32 MB or split the document into smaller parts.")
    data = path.read_bytes()
    pdf = PdfReader(io.BytesIO(data))
    if pdf.is_encrypted:
        raise ValueError("This PDF is locked. Use an authorized, unlocked copy or enter the claims manually.")
    if len(pdf.pages) > 120:
        raise ValueError("Split this PDF into sections of 120 pages or fewer.")
    rows, empty = [], []
    for i, page in enumerate(pdf.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if not text.strip():
            empty.append(i)
        if len(text) > 300000:
            raise ValueError("A page has too much text. Import a smaller section.")
        for item in candidates(text, i):
            rows.append(item)
            if len(rows) > 800:
                raise ValueError("Over 800 suggestions. Split the report into smaller sections.")
    return rows, empty, sha256(data).hexdigest()


def summary(data):
    """Create a letter-sized PDF in memory. No web renderer or untrusted HTML."""
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    pdf = QPdfWriter(buf)
    pdf.setPageSize(QPageSize(QPageSize.Letter))
    pdf.setResolution(72)
    pdf.setCreator("DarkIntel")
    pdf.setTitle("Claim results")
    p = QPainter(pdf)
    if not p.isActive():
        raise ValueError("Could not create the PDF.")
    width, height = pdf.width(), pdf.height()
    navy, slate, teal = "#10293f", "#425e73", "#00776c"
    margin = 28
    span = width - 2*margin
    title = str(data["case"].get("title") or data["case"].get("id") or "Report review")
    rows = data["results"]
    n = 0

    def font(size, bold=False):
        f = QFont("Arial")
        f.setPixelSize(size)
        f.setBold(bold)
        return f

    def write(x, y, text, size=10, color=navy, bold=False, limit=None):
        p.setFont(font(size, bold))
        p.setPen(QColor(color))
        s = p.fontMetrics().elidedText(str(text), Qt.ElideRight, limit or width-margin-x)
        p.drawText(x, y, s)

    def wrap(text, size, bold):
        layout = QTextLayout(" ".join(text.split()), font(size, bold), pdf)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(opt)
        layout.beginLayout()
        lines = []
        while True:
            ln = layout.createLine()
            if not ln.isValid():
                break
            ln.setLineWidth(span-130)
            # Qt gives UTF-16 offsets.
            lines.append((ln.textStart(), ln.textLength()))
        layout.endLayout()
        raw = layout.text().encode("utf-16-le")
        return [raw[2*i:2*(i+j)].decode("utf-16-le") for i,j in lines]

    def page():
        nonlocal n
        if n and not pdf.newPage():
            raise ValueError("Could not add a PDF page.")
        n += 1
        p.fillRect(margin, 21, span, 3, QColor(teal))
        write(margin, 46, "DARKINTEL   /   CLAIM RESULTS", 10, teal, True)
        write(width-108, 46, f"Page {n}", 10, slate)
        write(margin, 73, title, 18, navy, True, span)
        p.fillRect(margin, height-48, span, 1, QColor("#cddae1"))
        write(margin, height-32, "Private review   ·   Reviewer notes reflect the cited assessment. See the export for sources.", 9, slate)
        write(margin, height-18, "Input SHA-256   " + data["case_file_sha256"], 8, slate)
        return 92

    try:
        y = page()
        for i, (status, (fg, bg)) in enumerate(results.COLORS.items()):
            x = margin + i*(span//4)
            p.fillRect(x, y, span//4-5, 35, QColor(bg))
            total = sum(r["status"] == status for r in rows)
            write(x+8, y+22, f"{total}   {status}", 10, fg, True)
        y += 51
        write(margin, y, "Unsupported means the available records do not back a claim. Wrong requires a direct contradiction.", 9, slate)
        y += 18
        write(margin, y, "Public records alone cannot establish who was present. Unclear includes missing or failed checks.", 9, slate)
        y += 18
        if not rows:
            write(margin, y+15, "No claims were entered.")
        for i, r in enumerate(rows, 1):
            fg, bg = results.COLORS[r["status"]]
            origin = "  ·  ".join(str(s) for s in (r["source"], r["where"]) if s)
            pieces = [(f"{i}.  " + r["title"], 11, navy, True), (r["why"], 10, navy, False),
                      (origin, 9, slate, False), ("Next   " + r["next"], 9, teal, False)]
            lines = [(s, sz, col, bold) for txt, sz, col, bold in pieces for s in wrap(txt, sz, bold)]
            block = 20 + sum(z+4 for _,z,_,_ in lines)
            if y + min(block, height-150) > height-55:
                y = page()
            p.fillRect(margin, y, span, 1, QColor("#d9e4eb"))
            p.fillRect(margin, y+6, 101, 23, QColor(bg))
            write(margin+7, y+22, r["status"], 10, fg, True)
            y += 17
            for s, sz, col, bold in lines:
                if y > height-56:
                    y = page()+12
                    write(margin, y, f"{i}.  continued", 9, slate)
                write(margin+114, y, s, sz, col, bold)
                y += sz+4
            y += 2
    finally:
        p.end()
    del pdf
    buf.close()
    raw = bytes(buf.data())
    # Qt 6.8.0 can write a literal 2 instead of the closing dictionary
    # in the document info object. Keep all cross-reference offsets intact.
    bad = b"/Trapped /False\n2\nendobj"
    if bad in raw[:512]:
        raw = raw.replace(bad, b"/Trapped/False\n>>\nendobj", 1)
    # Fail visibly on platforms without usable fonts. Never deliver a blank summary.
    from pypdf import PdfReader
    pages = PdfReader(io.BytesIO(raw), strict=True).pages
    if not pages or not all(page.extract_text().strip() for page in pages):
        raise ValueError("The PDF has unreadable text. Check your installed desktop fonts and reopen DarkIntel.")
    return raw
