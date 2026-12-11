"""Побудова документів КР на основі офіційних шаблонів кафедри (python-docx).

Документ відкривається з шаблону, усе тіло після заданого елемента видаляється, а далі
вміст додається з використанням стилів шаблону: Heading 1–3 (автонумерація розділів),
«Заголовок (без номера)», «Заголовок (без зм.)», Normal, Caption, List Paragraph,
«Нумерация (дипл)». Рисунки й таблиці нумеруються в межах розділу (п. 4.2 методички).
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image

DASH_NUM_ID = "13"       # маркований список «–» шаблону ч2
REF_STYLE = "Нумерация (дипл)"
TEXT_WIDTH_CM = 16.5     # 21 − 3 − 1.5


def _set_cell_margins(cell, top=40, bottom=40, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcPr.append(mar)


def _repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def _cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_table_widths(t, widths, full_width: float = TEXT_WIDTH_CM):
    """Ширини стовпців у сітці таблиці (tblGrid), у клітинках і загальна ширина; фіксований макет."""
    total = sum(widths)
    scaled = [w * full_width / total for w in widths] if total > full_width else list(widths)
    tbl = t._tbl
    grid = tbl.tblGrid
    cols = grid.findall(qn("w:gridCol"))
    for col, w in zip(cols, scaled):
        col.set(qn("w:w"), str(int(Cm(w).twips)))
    tblPr = tbl.tblPr
    # Порядок дочірніх елементів tblPr задано схемою OOXML: tblStyle, tblW, jc, …, tblLayout, tblCellMar, tblLook
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        style = tblPr.find(qn("w:tblStyle"))
        if style is not None:
            style.addnext(tblW)
        else:
            tblPr.insert(0, tblW)
    tblW.set(qn("w:w"), str(int(Cm(sum(scaled)).twips))); tblW.set(qn("w:type"), "dxa")
    layout = tblPr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        after = [qn("w:tblCellMar"), qn("w:tblLook"), qn("w:tblCaption"), qn("w:tblDescription")]
        anchor = next((c for c in tblPr if c.tag in after), None)
        if anchor is not None:
            anchor.addprevious(layout)
        else:
            tblPr.append(layout)
    layout.set(qn("w:type"), "fixed")
    for row in t.rows:
        for ci, w in enumerate(scaled):
            row.cells[ci].width = Cm(w)


def _add_borders(t):
    tblPr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single"); el.set(qn("w:sz"), "4"); el.set(qn("w:color"), "000000")
        borders.append(el)
    anchor = next((c for c in tblPr if c.tag in (qn("w:shd"), qn("w:tblLayout"), qn("w:tblCellMar"),
                                                    qn("w:tblLook"))), None)
    if anchor is not None:
        anchor.addprevious(borders)
    else:
        tblPr.append(borders)


class KrDoc:
    def __init__(self, template: str | Path, keep_until: int | None = None):
        self.doc = Document(str(template))
        self.body = self.doc.element.body
        if keep_until is not None:
            children = [c for c in self.body if c.tag != qn("w:sectPr")]
            for el in children[keep_until:]:
                self.body.remove(el)
        self.chapter_no = 0
        self.appendix = None
        self.fig_no = 0
        self.tab_no = 0
        self.formula_no = 0
        self.figures: list[str] = []
        self.tables: list[str] = []

    def _has_style(self, name: str) -> bool:
        return any(st.name == name for st in self.doc.styles)

    def _style(self, name: str, fallback: str = "Normal") -> str:
        return name if self._has_style(name) else fallback

    # ------------------------------------------------------------------ базові
    def _append(self, el):
        sect = self.body.find(qn("w:sectPr"))
        if sect is not None:
            sect.addprevious(el)
        else:
            self.body.append(el)
        return el

    def paragraph(self, text: str = "", style: str | None = "Normal", align=None, indent=True,
                  bold=False, italic=False, size=None, keep_next=False, space_after=None,
                  space_before=None, line=None):
        p = self.doc.add_paragraph(style=style)
        if text:
            self._runs(p, text, bold=bold, italic=italic, size=size)
        pf = p.paragraph_format
        if align is not None:
            p.alignment = align
        if not indent:
            pf.first_line_indent = Cm(0)
        if keep_next:
            pf.keep_with_next = True
        if space_after is not None:
            pf.space_after = Pt(space_after)
        if space_before is not None:
            pf.space_before = Pt(space_before)
        if line is not None:
            pf.line_spacing = line
        return p

    @staticmethod
    def _runs(p, text, bold=False, italic=False, size=None, font=None):
        """Розмітка: **жирний** (лише на межі слова, тож x**2 не зачіпається), `моно`."""
        parts = re.split(r"((?<![\w)\]])\*\*(?=\S).+?(?<=\S)\*\*(?![\w(])|`.+?`)", text)
        for part in parts:
            if not part:
                continue
            b, i, mono = bold, italic, False
            if part.startswith("**") and part.endswith("**"):
                part, b = part[2:-2], True
            elif part.startswith("`") and part.endswith("`"):
                part, mono = part[1:-1], True
            r = p.add_run(part)
            r.bold = b or None
            r.italic = i or None
            if size:
                r.font.size = Pt(size)
            if mono or font:
                name = "Courier New" if mono else font
                r.font.name = name
                rpr = r._element.get_or_add_rPr()
                rpr.rFonts.set(qn("w:hAnsi"), name)
                rpr.rFonts.set(qn("w:cs"), name)
                if mono and not size:
                    r.font.size = Pt(12)
        return p

    def p(self, text: str, **kw):
        return self.paragraph(text, **kw)

    def page_break(self):
        p = self.doc.add_paragraph(style="Normal")
        p.add_run().add_break(WD_BREAK.PAGE)
        return p

    # --------------------------------------------------------------- заголовки
    def chapter(self, title: str):
        self.chapter_no += 1
        self.fig_no = self.tab_no = self.formula_no = 0
        return self.doc.add_paragraph(title, style="Heading 1")

    def h2(self, title: str):
        return self.doc.add_paragraph(title, style="Heading 2")

    def h3(self, title: str):
        return self.doc.add_paragraph(title, style="Heading 3")

    def unnumbered(self, title: str, in_toc: bool = True):
        style = "Заголовок (без номера)" if in_toc else "Заголовок (без зм.)"
        return self.doc.add_paragraph(title, style=style)

    def appendix_heading(self, letter: str, title: str):
        """Додаток: «Додаток А» рядком вище, назва по центру (п. 4.4 методички)."""
        self.appendix = letter
        self.fig_no = self.tab_no = 0
        h = self.doc.add_paragraph(f"Додаток {letter}", style="Заголовок (без номера)")
        h.paragraph_format.space_after = Pt(0)
        self.paragraph(title, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, bold=True, space_after=12)
        return h

    # ----------------------------------------------------------------- списки
    def bullets(self, items, level: int = 0, num_id: str = DASH_NUM_ID):
        out = []
        for i, item in enumerate(items):
            p = self.doc.add_paragraph(style="List Paragraph")
            self._runs(p, item)
            pPr = p._p.get_or_add_pPr()
            numPr = OxmlElement("w:numPr")
            il = OxmlElement("w:ilvl"); il.set(qn("w:val"), str(level))
            ni = OxmlElement("w:numId"); ni.set(qn("w:val"), num_id)
            numPr.append(il); numPr.append(ni)
            pPr.insert(0, numPr) if pPr.find(qn("w:pStyle")) is None else pPr.find(qn("w:pStyle")).addnext(numPr)
            p.paragraph_format.first_line_indent = Cm(0)
            out.append(p)
        return out

    def lettered(self, items):
        """Перелік «а) б) в)» з абзацного відступу (п. 4.2 методички)."""
        letters = "абвгґдежзиклмнпрстуфхцчшщюя"
        for i, item in enumerate(items):
            self.paragraph(f"{letters[i]}) {item}")

    def numbered(self, items, start: int = 1):
        for i, item in enumerate(items, start=start):
            self.paragraph(f"{i}) {item}")

    # ---------------------------------------------------------------- рисунки
    def _label(self, kind: str) -> str:
        if self.appendix:
            prefix = self.appendix
        else:
            prefix = str(self.chapter_no)
        if kind == "fig":
            self.fig_no += 1
            return f"{prefix}.{self.fig_no}"
        self.tab_no += 1
        return f"{prefix}.{self.tab_no}"

    def next_fig(self) -> str:
        prefix = self.appendix or str(self.chapter_no)
        return f"{prefix}.{self.fig_no + 1}"

    def next_tab(self, k: int = 1) -> str:
        prefix = self.appendix or str(self.chapter_no)
        return f"{prefix}.{self.tab_no + k}"

    def figure(self, path: str | Path, caption: str, width_cm: float | None = None,
               max_height_cm: float = 21.0):
        path = Path(path)
        with Image.open(path) as im:
            w, h = im.size
        width = width_cm or TEXT_WIDTH_CM
        if width * h / w > max_height_cm:
            width = max_height_cm * w / h
        p = self.paragraph(style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False,
                           keep_next=True, space_before=6, line=1.0)
        p.add_run().add_picture(str(path), width=Cm(width))
        label = self._label("fig")
        cap = self.doc.add_paragraph(f"Рисунок {label} – {caption}", style=self._style("Caption"))
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.first_line_indent = Cm(0)
        for r in cap.runs:
            r.font.size = Pt(14)
            r.bold = False
        self.figures.append(label)
        return label

    def figure_pair(self, paths: list, caption: str, parts: list[str], max_height_cm: float = 9.0):
        """Рисунок із двох частин (а, б), розміщених одна під одною."""
        for i, (path, letter) in enumerate(zip(paths, "аб")):
            with Image.open(path) as im:
                w, h = im.size
            width = min(TEXT_WIDTH_CM, max_height_cm * w / h)
            p = self.paragraph(style="Normal", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False,
                               keep_next=True, space_before=6 if i == 0 else 0, line=1.0)
            p.add_run().add_picture(str(path), width=Cm(width))
            self.paragraph(f"{letter})", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, keep_next=True, line=1.0)
        legend = "; ".join(f"{l} – {t}" for l, t in zip("аб", parts))
        label = self._label("fig")
        cap = self.doc.add_paragraph(f"Рисунок {label} – {caption}: {legend}", style=self._style("Caption"))
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.first_line_indent = Cm(0)
        for r in cap.runs:
            r.font.size = Pt(14)
            r.bold = False
        self.figures.append(label)
        return label

    # ---------------------------------------------------------------- таблиці
    def table(self, title: str, header: list[str] | None, rows: list[list[str]],
              widths: list[float] | None = None, font_size: int = 12, header_bold: bool = True,
              first_col_bold: bool = False, center_cols: tuple = ()):
        label = self._label("tab")
        cap = self.paragraph(f"Таблиця {label} – {title}", indent=False, keep_next=True,
                             align=WD_ALIGN_PARAGRAPH.LEFT, space_before=6)
        ncols = len(header) if header else len(rows[0])
        t = self.doc.add_table(rows=0, cols=ncols)
        if self._has_style("Table Grid"):
            t.style = self.doc.styles["Table Grid"]
        else:
            _add_borders(t)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        all_rows = ([header] if header else []) + rows
        for ri, row in enumerate(all_rows):
            cells = t.add_row().cells
            _cant_split(t.rows[ri])
            for ci, value in enumerate(row):
                cell = cells[ci]
                cell.text = ""
                para = cell.paragraphs[0]
                lines = str(value).split("\n")
                for li, line in enumerate(lines):
                    pp = para if li == 0 else cell.add_paragraph()
                    pf = pp.paragraph_format
                    pf.first_line_indent = Cm(0)
                    pf.line_spacing = 1.0
                    pf.space_after = Pt(0)
                    is_head = header is not None and ri == 0
                    pp.alignment = (WD_ALIGN_PARAGRAPH.CENTER if is_head or ci in center_cols
                                    else WD_ALIGN_PARAGRAPH.LEFT)
                    self._runs(pp, line, bold=(is_head and header_bold) or (first_col_bold and ci == 0),
                               size=font_size)
                _set_cell_margins(cell)
        if header:
            _repeat_header(t.rows[0])
        set_table_widths(t, widths or [TEXT_WIDTH_CM / ncols] * ncols)
        # Короткі таблиці не розриваються між сторінками (абзаци всіх рядків, крім останнього,
        # «не відривати від наступного»), тому позначка «Продовження таблиці» для них не потрібна
        if len(all_rows) <= 14:
            for row in t.rows[:-1]:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        para.paragraph_format.keep_with_next = True
        # абзац після таблиці
        self.paragraph("", space_after=0, line=1.0)
        self.tables.append(label)
        return label

    def kv_table(self, title, rows, widths=(4.5, 12.0), font_size=12):
        return self.table(title, None, rows, list(widths), font_size=font_size, first_col_bold=True)

    # ---------------------------------------------------------------- формули
    def formula(self, text: str) -> str:
        self.formula_no += 1
        label = f"{self.chapter_no}.{self.formula_no}"
        p = self.paragraph(style="Normal", indent=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                           space_before=6, space_after=6)
        tabs = p.paragraph_format.tab_stops
        tabs.add_tab_stop(Cm(TEXT_WIDTH_CM / 2), alignment=1)      # центр
        tabs.add_tab_stop(Cm(TEXT_WIDTH_CM), alignment=2)          # праворуч
        p.add_run("\t")
        self._runs(p, text, italic=True)
        p.add_run(f"\t({label})")
        return label

    # -------------------------------------------------------------- код
    def code(self, text: str, size: int = 10):
        for line in text.rstrip("\n").split("\n"):
            p = self.paragraph(style="Normal", indent=False, align=WD_ALIGN_PARAGRAPH.LEFT,
                               line=1.0, space_after=0)
            r = p.add_run(line.replace("\t", "    ") or " ")
            r.font.name = "Courier New"
            r.font.size = Pt(size)
            rpr = r._element.get_or_add_rPr()
            rpr.rFonts.set(qn("w:hAnsi"), "Courier New")
            rpr.rFonts.set(qn("w:cs"), "Courier New")
            rpr.rFonts.set(qn("w:eastAsia"), "Courier New")

    # ---------------------------------------------------------------- зміст
    def toc(self, levels: str = "1-3"):
        p = self.paragraph(style="Normal", indent=False)
        r1 = p.add_run(); fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "begin"); r1._r.append(fc)
        r2 = p.add_run(); it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve")
        it.text = f' TOC \\o "{levels}" \\h \\z \\u '; r2._r.append(it)
        r3 = p.add_run(); fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "separate"); r3._r.append(fc)
        p.add_run("Зміст оновлюється автоматично під час відкриття документа (F9 – оновити поле).")
        r4 = p.add_run(); fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), "end"); r4._r.append(fc)
        self.update_fields_on_open()
        return p

    def update_fields_on_open(self):
        settings = self.doc.settings.element
        if settings.find(qn("w:updateFields")) is None:
            el = OxmlElement("w:updateFields"); el.set(qn("w:val"), "true")
            # За схемою OOXML updateFields передує hdrShapeDefaults, footnotePr, endnotePr, compat, …
            later = {qn(f"w:{n}") for n in ("hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars",
                                             "rsids", "mathPr", "attachedSchema", "themeFontLang",
                                             "clrSchemeMapping", "doNotIncludeSubdocsInStats",
                                             "doNotAutoCompressPictures", "forceUpgrade", "captions",
                                             "readModeInkLockDown", "smartTagType", "shapeDefaults",
                                             "doNotEmbedSmartTags", "decimalSymbol", "listSeparator")}
            anchor = next((c for c in settings if c.tag in later), None)
            if anchor is not None:
                anchor.addprevious(el)
            else:
                settings.append(el)

    # -------------------------------------------------------------- джерела
    def references(self, items):
        for item in items:
            p = self.doc.add_paragraph(style=REF_STYLE)
            self._runs(p, item)

    def save(self, path):
        self.doc.save(str(path))


# ------------------------------------------------------------ заміна тексту
def replace_in_paragraph(paragraph, old: str, new: str) -> bool:
    """Заміна тексту з урахуванням розбиття на runs; форматування першого run зберігається."""
    full = "".join(r.text for r in paragraph.runs)
    if old not in full:
        return False
    full = full.replace(old, new)
    runs = paragraph.runs
    runs[0].text = full
    for r in runs[1:]:
        r.text = ""
    return True


def set_paragraph_text(paragraph, text: str):
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(text)
        return
    runs[0].text = text
    for r in runs[1:]:
        r.text = ""


def clone_after(element, new_element):
    element.addnext(new_element)
    return new_element


def deep(el):
    return copy.deepcopy(el)
