#!/usr/bin/env python3
"""Builds the Word (.docx) and PDF deliverables from the Markdown sources in docs/.

    <python with python-docx> scripts/docs/build_docs.py [--out DIR] [names...]
Supports the Markdown used in docs/: front matter, headings, paragraphs with **bold**,
*italic* and `code`, bullet/numbered lists, pipe tables, images and fenced code blocks.
PDFs are made with LibreOffice (soffice --headless).
"""
import argparse
import re
import subprocess
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
DEFAULT_OUT = Path.home() / "Desktop/Innovatech CS3/2 Documents"
NAVY, BLUE, PALE, BORDER = "183B56", "2C6E9B", "EAF2F7", "C9D3DB"
# Copied from the CS2 repository (innovatech-cs2/scripts/docs/build_docs.py); only these names changed.
# Key: the source path under docs/ without ".md". Value: the file name in the delivery folder.
DELIVERABLES = {
    "start-here": "0 Start here",
    "analysis-requirements": "Innovatech CS3 - 01 Analysis and Requirements",
    "architecture-design": "Innovatech CS3 - 02 Architecture Design",
    "parts/automation": "Innovatech CS3 - 03 Lifecycle Automation",
    "parts/identity": "Innovatech CS3 - 04 Identity Provider Configuration",
    "parts/iam": "Innovatech CS3 - 05 IAM Implementation Report",
    "parts/edge-and-desktop": "Innovatech CS3 - 06 Edge and Desktop Access",
    "parts/api": "Innovatech CS3 - 07 API Documentation",
    "parts/logging": "Innovatech CS3 - 08 Log Management Configuration",
    "parts/monitoring": "Innovatech CS3 - 09 Monitoring Dashboard Configuration",
    "test-plan": "Innovatech CS3 - 10 Test Plan and Results",
    "security-implementation-report": "Innovatech CS3 - 11 Security Implementation Report",
    "runbooks": "Innovatech CS3 - 12 Operational Documentation and Runbooks",
    "cost-report": "Innovatech CS3 - 13 Cost Management Report",
    "licensing": "Innovatech CS3 - 14 Licensing and Pay-per-use",
    "ai-usage-log": "Innovatech CS3 - 15 AI Usage Log",
    "reflection": "Innovatech CS3 - 16 Individual Reflection",
    "review-and-demo": "Innovatech CS3 - Review, demo and how it works",
    "demo-guide": "Innovatech CS3 - Demo guide",
    # Portflow: one evidence document per learning outcome, and the collection description.
    "portfolio/LO1-interoperability": "CS3 - LO1 Interoperability",
    "portfolio/LO2-securing": "CS3 - LO2 Securing",
    "portfolio/LO3-automation": "CS3 - LO3 Automation",
    "portfolio/LO4-manage-and-control": "CS3 - LO4 Manage and Control",
    "portfolio/LO5-professional-standard": "CS3 - LO5 Professional Standard",
    "portfolio/LO6-personal-leadership": "CS3 - LO6 Personal Leadership",
    "portfolio/collection-description": "CS3 - Collection description",
}
INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\[[^\]]+\]\([^)]+\))")


def shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def borders(table):
    tblpr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:color"), BORDER)
        b.append(e)
    tblpr.append(b)


CODE_FONT = "Courier New"
PLAIN = False  # front matter "text_color: black": code and links in running text keep the text colour


def ink(color):
    return "000000" if PLAIN else color


def pin_font(style, name):
    """Sets one font on all scripts and drops the theme fonts that would override it."""
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rf.attrib.pop(qn(f"w:{a}"), None)
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{a}"), name)


def add_inline(par, text, size=None, bold_all=False, color=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = par.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            run = par.add_run(part[1:-1])
            run.font.name = CODE_FONT
            run.font.size = Pt((size or 10) - 1)
            run.font.color.rgb = RGBColor.from_string(ink("7B2D26"))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = par.add_run(part[1:-1])
            run.italic = True
        elif part.startswith("[") and (m := re.match(r"\[([^\]]+)\]\(([^)]+)\)", part)):
            run = par.add_run(m.group(1))
            run.font.color.rgb = RGBColor.from_string(ink(BLUE))
        else:
            run = par.add_run(part)
        if size:
            run.font.size = Pt(size)
        if bold_all:
            run.bold = True
        if color:
            run.font.color.rgb = RGBColor.from_string(color)


def new_document(meta):
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = sec.bottom_margin = Inches(0.7)
    sec.left_margin = sec.right_margin = Inches(0.8)
    normal = doc.styles["Normal"]
    pin_font(normal, "Arial")
    normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(5)
    for level, size, color in ((1, 16, NAVY), (2, 13, BLUE), (3, 11, NAVY)):
        st = doc.styles[f"Heading {level}"]
        pin_font(st, "Arial")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(14 if level == 1 else 10)
        st.paragraph_format.space_after = Pt(4)
    # title block
    p = doc.add_paragraph()
    add_inline(p, meta.get("title", ""), size=22, bold_all=True, color=NAVY)
    if meta.get("subtitle"):
        p = doc.add_paragraph()
        add_inline(p, meta["subtitle"], size=12, color=BLUE)
    p = doc.add_paragraph()
    add_inline(p, f"{meta.get('author', '')} · {meta.get('org', 'Fontys ICT MA-NCA')} · {meta.get('date', '')}", size=9, color="666666")
    footer = sec.footer.paragraphs[0]
    footer.text = meta.get("footer") or f"{meta.get('title', '')} — {meta.get('author', '')}"
    footer.runs[0].font.size = Pt(8)
    footer.runs[0].font.color.rgb = RGBColor.from_string("888888")
    return doc


def add_table(doc, rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    header, body = cells[0], [r for r in cells[2:]]
    table = doc.add_table(rows=1 + len(body), cols=len(header))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    borders(table)
    tr_pr = table.rows[0]._tr.get_or_add_trPr()  # header row: never split, repeat on each page
    for tag in ("w:cantSplit", "w:tblHeader"):
        tr_pr.append(OxmlElement(tag))
    for i, text in enumerate(header):
        cell = table.rows[0].cells[i]
        shade(cell, NAVY)
        cell.paragraphs[0].text = ""
        cell.paragraphs[0].paragraph_format.keep_with_next = True
        add_inline(cell.paragraphs[0], text, size=8.5, bold_all=True, color="FFFFFF")
    for r, row in enumerate(body, start=1):
        for i in range(len(header)):
            cell = table.rows[r].cells[i]
            if r % 2 == 0:
                shade(cell, PALE)
            cell.paragraphs[0].text = ""
            add_inline(cell.paragraphs[0], row[i] if i < len(row) else "", size=8.5)
    doc.add_paragraph()


def convert(md_path, out_dir):
    text = md_path.read_text()
    meta = {}
    if text.startswith("---"):
        _, fm, text = text.split("---", 2)
        for line in fm.strip().splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip().strip("\"")  # YAML may quote a value
    global CODE_FONT, PLAIN
    CODE_FONT = meta.get("code_font", "Courier New")  # the portfolio uses Arial only
    PLAIN = meta.get("text_color") == "black"
    doc = new_document(meta)
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            p = doc.add_paragraph()
            run = p.add_run("\n".join(block))
            run.font.name = CODE_FONT
            run.font.size = Pt(8)
            p.paragraph_format.left_indent = Inches(0.2)
        elif line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            add_table(doc, rows)
            continue
        elif m := re.match(r"^(#{1,3}) (.*)", line):
            doc.add_heading(m.group(2), level=len(m.group(1)))
        elif m := re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", line):
            img = (md_path.parent / m.group(2)).resolve()
            if img.exists():
                pic = doc.add_picture(str(img), width=Inches(6.7))
                if pic.height > Inches(6.5):  # tall shots: cap height so they share a page
                    pic.width, pic.height = int(pic.width * Inches(6.5) / pic.height), Inches(6.5)
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap = doc.add_paragraph()
                add_inline(cap, m.group(1), size=8.5, color="666666")
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif line.strip() == "---":
            pass  # horizontal rule: the headings already separate sections
        elif m := re.match(r"^(\s*)([-*]|\d+\.) (.*)", line):
            bullet = m.group(2) in "-*"
            style = ("List Bullet" if bullet else "List Number") + (" 2" if m.group(1) else "")
            item = [m.group(3)]
            # wrapped item: indented follow-on lines belong to the same item
            while i + 1 < len(lines) and re.match(r"^\s+\S", lines[i + 1]) and not re.match(r"^\s*([-*]|\d+\.) ", lines[i + 1]):
                i += 1
                item.append(lines[i].strip())
            if bullet:
                p = doc.add_paragraph(style=style)
                add_inline(p, " ".join(item))
            else:  # literal numbers: Word's list numbering would continue across separate lists
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.5 if m.group(1) else 0.25)
                p.paragraph_format.first_line_indent = Inches(-0.25)
                add_inline(p, f"{m.group(2)}\t" + " ".join(item))
        elif line.strip():
            para = [line]
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"^(#|\||!\[|```|\s*[-*] |\s*\d+\. )", lines[i + 1]):
                i += 1
                para.append(lines[i])
            p = doc.add_paragraph()
            add_inline(p, " ".join(para))
        i += 1
    key = md_path.resolve().relative_to(DOCS).with_suffix("").as_posix()
    name = DELIVERABLES.get(key, md_path.stem)
    word_dir = out_dir / "Word"  # editable copies; the PDFs sit at the top of the folder
    word_dir.mkdir(exist_ok=True)
    out = word_dir / f"{name}.docx"
    doc.save(out)
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(out)],
                   check=True, capture_output=True, timeout=180)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("names", nargs="*", help="docs/<name>.md (default: all deliverables that exist)")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    names = args.names or [n for n in DELIVERABLES if (DOCS / f"{n}.md").exists()]
    for n in names:
        print("built", convert(DOCS / f"{n}.md", args.out))


if __name__ == "__main__":
    main()
