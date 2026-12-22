"""Bounded in-memory output for tabular owner reports."""
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re
from xml.etree.ElementTree import Element, SubElement, tostring
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw, ImageFont

MAX_PDF_PAGES = 30
FONT_CANDIDATES = (
    Path("C:/Windows/Fonts/Nirmala.ttc"),
    Path("C:/Windows/Fonts/segoeui.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
)


def clean(value):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(value))


def _column_name(index: int) -> str:
    name = ""
    current = index + 1
    while current:
        current, remainder = divmod(current - 1, 26)
        name = chr(65 + remainder) + name
    return name



def workbook_styles():
    return """<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="1">
    <numFmt numFmtId="164" formatCode="#,##0.00##;[Red](#,##0.00##)"/>
  </numFmts>
  <fonts count="2">
    <font><sz val="11"/><name val="Calibri"/></font>
    <font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFBE185D"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFF0F6"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="1">
    <border><left/><right/><top/><bottom/><diagonal/></border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1" applyAlignment="1">
      <alignment vertical="center" wrapText="1"/>
    </xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
    <xf numFmtId="164" fontId="0" fillId="3" borderId="0" xfId="0" applyNumberFormat="1" applyFill="1"/>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>"""


def workbook(rows):
    rows = list(rows)

    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sheet = Element("worksheet", xmlns=ns)

    views = SubElement(sheet, "sheetViews")
    view = SubElement(views, "sheetView", workbookViewId="0")

    SubElement(
        view,
        "pane",
        ySplit="1",
        topLeftCell="A2",
        activePane="bottomLeft",
        state="frozen",
    )

    SubElement(
        view,
        "selection",
        pane="bottomLeft",
        activeCell="A2",
        sqref="A2",
    )

    columns = SubElement(sheet, "cols")

    widths = (34, 18, 15, 15, 52, 14, 28)

    column_count = max(
        (len(row) for row in rows),
        default=1,
    )

    for index in range(column_count):
        width = widths[index] if index < len(widths) else 24

        SubElement(
            columns,
            "col",
            min=str(index + 1),
            max=str(index + 1),
            width=str(width),
            customWidth="1",
        )

    data = SubElement(sheet, "sheetData")

    for index, values in enumerate(rows, 1):
        row = SubElement(data, "row", r=str(index))

        if index == 1:
            row.set("ht", "28")
            row.set("customHeight", "1")

        for column, value in enumerate(values):
            cell = SubElement(
                row,
                "c",
                r=f"{_column_name(column)}{index}",
            )

            alternate = index % 2 == 0

            numeric = (
                isinstance(value, (Decimal, int))
                and not isinstance(value, bool)
            )

            # Excel numeric cells preserve approximately
            # 15 significant decimal digits.
            if numeric:
                decimal_value = Decimal(value)

                numeric = (
                    decimal_value.is_finite()
                    and len(decimal_value.normalize().as_tuple().digits) <= 15
                    and abs(decimal_value) < Decimal("1E15")
                )

            if index == 1:
                cell.set("s", "1")
            elif numeric and isinstance(value, Decimal):
                cell.set("s", "4" if alternate else "3")
            else:
                cell.set("s", "2" if alternate else "0")

            if numeric:
                SubElement(cell, "v").text = str(value)
            else:
                cell.set("t", "inlineStr")

                SubElement(
                    SubElement(cell, "is"),
                    "t",
                    {"xml:space": "preserve"},
                ).text = clean(value)

    if rows:
        SubElement(
            sheet,
            "autoFilter",
            ref=f"A1:{_column_name(column_count - 1)}{len(rows)}",
        )

    output = BytesIO()

    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>""",
        )

        relationships = "http://schemas.openxmlformats.org/package/2006/relationships"
        office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

        archive.writestr(
            "_rels/.rels",
            f'<Relationships xmlns="{relationships}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        )

        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            f'<Relationships xmlns="{relationships}"><Relationship Id="rId1" Type="{office}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="{office}/styles" Target="styles.xml"/></Relationships>',
        )

        archive.writestr(
            "xl/workbook.xml",
            f'<workbook xmlns="{ns}" xmlns:r="{office}"><sheets><sheet name="Report" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )

        archive.writestr(
            "xl/styles.xml",
            workbook_styles(),
        )

        archive.writestr(
            "xl/worksheets/sheet1.xml",
            tostring(sheet, encoding="utf-8"),
        )

    return output.getvalue()


def _load_font(size: int):
    for candidate in FONT_CANDIDATES:
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)



class ReportTooLarge(ValueError):
    pass

def wrap_pixels(value, font, width):
    result = []

    for paragraph in clean(value).splitlines() or [""]:
        line = ""

        for character in paragraph:
            candidate = line + character

            if line and font.getlength(candidate) > width:
                result.append(line)
                line = character
            else:
                line = candidate

        result.append(line)

    return result or [""]

def pdf(title, section, start, end, rows):
    font = _load_font(16)
    small = _load_font(13)
    heading = _load_font(26)

    title_lines = wrap_pixels(title, heading, 750)

    header_top = max(166, 94 + len(title_lines) * 32)
    body_top = header_top + 38
    per_page = min(32, (1020 - body_top) // 25)

    if per_page < 1:
        raise ReportTooLarge("Report title exceeds page capacity")

    prepared_rows = []

    for metric, currency, value in rows:
        metric_lines = wrap_pixels(metric, small, 450)
        currency_lines = wrap_pixels(currency, small, 85)
        value_lines = wrap_pixels(value, small, 175)

        count = max(
            len(metric_lines),
            len(currency_lines),
            len(value_lines),
        )

        for index in range(count):
            prepared_rows.append((
                metric_lines[index] if index < len(metric_lines) else "",
                currency_lines[index] if index < len(currency_lines) else "",
                value_lines[index] if index < len(value_lines) else "",
            ))

    total = max(
        1,
        (len(prepared_rows) + per_page - 1) // per_page,
    )

    if total > MAX_PDF_PAGES:
        raise ReportTooLarge("PDF exceeds the maximum page count")

    pages = []

    try:
        for number in range(total):
            page = Image.new("RGB", (850, 1100), "white")
            pages.append(page)
            draw = ImageDraw.Draw(page)

            draw.rectangle(
                (0, 0, 850, 14),
                fill="#BE185D",
            )

            for index, line in enumerate(title_lines):
                draw.text(
                    (42, 34 + index * 32),
                    line,
                    font=heading,
                    fill="#581C87",
                )

            draw.text(
                (42, header_top - 52),
                f"Section: {section.title()} | Period: {start} to {end}",
                font=font,
                fill="#180C24",
            )

            draw.text(
                (42, header_top - 27),
                "Confidential plaintext export - keep in private storage.",
                font=small,
                fill="#BE185D",
            )

            draw.rectangle(
                (42, header_top, 808, header_top + 30),
                fill="#FBCFE8",
            )

            for x, label in (
                (52, "Metric"),
                (520, "Currency"),
                (620, "Value"),
            ):
                draw.text(
                    (x, header_top + 7),
                    label,
                    font=small,
                    fill="#581C87",
                )

            page_rows = prepared_rows[
                number * per_page:(number + 1) * per_page
            ]

            for index, values in enumerate(page_rows):
                top = body_top + index * 25

                if index % 2:
                    draw.rectangle(
                        (42, top - 2, 808, top + 21),
                        fill="#FFF0F6",
                    )

                for x, value in zip((52, 520, 620), values):
                    draw.text(
                        (x, top),
                        value,
                        font=small,
                        fill="#180C24",
                    )

            draw.text(
                (42, 1044),
                f"LifeVault | Page {number + 1} / {total}",
                font=small,
                fill="#581C87",
            )

        output = BytesIO()

        pages[0].save(
            output,
            format="PDF",
            save_all=True,
            append_images=pages[1:],
            resolution=100,
        )

        return output.getvalue()

    finally:
        for page in pages:
            page.close()
