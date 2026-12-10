"""Create manuscript downloads from the current persisted scene versions."""
from html import escape
from io import BytesIO
from pathlib import Path
import os
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

MIME_TYPES = {
    "markdown": ("md", "text/markdown"),
    "txt": ("txt", "text/plain"),
    "docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pdf": ("pdf", "application/pdf"),
    "epub": ("epub", "application/epub+zip"),
}


def _chapters(chapters: list[dict]):
    for chapter in chapters:
        yield f"Chapter {chapter['number']} · {chapter['title']}", [scene["prose"] for scene in chapter["scenes"]]


def _document(title: str, chapters: list[dict]) -> bytes:
    from docx import Document
    doc = Document()
    doc.add_heading(title, 0)
    for heading, scenes in _chapters(chapters):
        doc.add_heading(heading, 1)
        for index, scene in enumerate(scenes):
            if index:
                doc.add_paragraph("⁂")
            for paragraph in scene.splitlines():
                if paragraph.strip():
                    doc.add_paragraph(paragraph)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def _pdf(title: str, chapters: list[dict]) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos
    font = Path(os.environ.get("NOVEL_PDF_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    if not font.is_file():
        raise RuntimeError("Set NOVEL_PDF_FONT to a Unicode TrueType font.")
    pdf = FPDF()
    pdf.set_title(title)
    pdf.add_font("Manuscript", fname=str(font))
    pdf.add_page()
    pdf.set_font("Manuscript", size=20)
    pdf.multi_cell(0, 10, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    for heading, scenes in _chapters(chapters):
        pdf.add_page()
        pdf.set_font("Manuscript", size=16)
        pdf.multi_cell(0, 9, heading, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(3)
        pdf.set_font("Manuscript", size=11)
        pdf.multi_cell(0, 6, "\n\n⁂\n\n".join(scenes), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    return bytes(pdf.output())


def _xhtml(title: str, body: str) -> str:
    return (f'<?xml version="1.0" encoding="utf-8"?>'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            f'<head><title>{escape(title)}</title></head><body>{body}</body></html>')


def _epub(title: str, chapters: list[dict], identifier: str, language: str) -> bytes:
    from datetime import datetime, timezone
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("mimetype", "application/epub+zip", compress_type=ZIP_STORED)
        archive.writestr("META-INF/container.xml",
                         '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                         '<rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/>'
                         '</rootfiles></container>')
        manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>']
        spine = []
        toc = []
        for index, (heading, scenes) in enumerate(_chapters(chapters), start=1):
            filename = f"chapter-{index}.xhtml"
            manifest.append(f'<item id="c{index}" href="{filename}" media-type="application/xhtml+xml"/>')
            spine.append(f'<itemref idref="c{index}"/>')
            toc.append(f'<li><a href="{filename}">{escape(heading)}</a></li>')
            body = "<hr/>".join("".join(f"<p>{escape(p)}</p>" for p in scene.splitlines() if p.strip())
                                for scene in scenes)
            archive.writestr(filename, _xhtml(heading, f"<h1>{escape(heading)}</h1>{body}"))
        archive.writestr("nav.xhtml", _xhtml(title, f'<nav epub:type="toc"><h1>{escape(title)}</h1>'
                                            f'<ol>{"".join(toc)}</ol></nav>'))
        modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        archive.writestr("book.opf",
                         '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="book">'
                         '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                         f'<dc:identifier id="book">urn:uuid:{escape(identifier)}</dc:identifier>'
                         f'<dc:title>{escape(title)}</dc:title><dc:language>{escape(language)}</dc:language>'
                         f'<meta property="dcterms:modified">{modified}</meta></metadata>'
                         f'<manifest>{"".join(manifest)}</manifest><spine>{"".join(spine)}</spine></package>')
    return output.getvalue()


def render(format_name: str, title: str, chapters: list[dict], identifier: str, language: str = "en") -> bytes:
    if format_name == "docx":
        return _document(title, chapters)
    if format_name == "pdf":
        return _pdf(title, chapters)
    if format_name == "epub":
        return _epub(title, chapters, identifier, language)
    markdown = format_name == "markdown"
    lines = [f"# {title}" if markdown else title]
    for heading, scenes in _chapters(chapters):
        lines.extend([f"## {heading}" if markdown else heading, ("\n\n---\n\n" if markdown else "\n\n⁂\n\n").join(scenes)])
    return ("\n\n".join(lines) + "\n").encode()
