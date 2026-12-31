"""Create manuscript downloads from the current persisted scene versions."""
from html import escape
from io import BytesIO
from pathlib import Path
import os
import re
import subprocess
import unicodedata
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

MIME_TYPES = {
    "markdown": ("md", "text/markdown"),
    "txt": ("txt", "text/plain"),
    "docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "pdf": ("pdf", "application/pdf"),
    "epub": ("epub", "application/epub+zip"),
}

# Control characters that XML forbids. A single one makes a DOCX or EPUB file invalid.
_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_LANGUAGE_CODES = {
    "arabic": "ar", "bengali": "bn", "chinese": "zh", "dutch": "nl", "english": "en", "french": "fr",
    "german": "de", "greek": "el", "gujarati": "gu", "hebrew": "he", "hindi": "hi", "indonesian": "id",
    "italian": "it", "japanese": "ja", "kannada": "kn", "korean": "ko", "malayalam": "ml", "marathi": "mr",
    "persian": "fa", "polish": "pl", "portuguese": "pt", "punjabi": "pa", "russian": "ru", "spanish": "es",
    "swedish": "sv", "tamil": "ta", "telugu": "te", "thai": "th", "turkish": "tr", "ukrainian": "uk",
    "urdu": "ur", "vietnamese": "vi",
}


def language_code(name: str | None) -> str:
    """Return the BCP 47 code EPUB readers expect. "und" marks a language this table does not know."""
    text = (name or "English").strip()
    if re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", text):
        return text
    first = re.match(r"\w+", text.casefold())
    return _LANGUAGE_CODES.get(first.group() if first else "", "und")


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


def _candidate_fonts(character: str) -> list[tuple[Path, int]]:
    """List fonts that may contain a character, starting with the ones the operator configured."""
    configured = [(Path(item), 0) for item in os.environ.get("NOVEL_PDF_FALLBACK_FONTS", "").split(os.pathsep) if item]
    try:
        found = subprocess.run(["fc-list", f":charset={ord(character):x}", "--format=%{file}\t%{index}\n"],
                               capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return configured
    installed = {(Path(file), int(index) & 0xFFFF) for file, _, index in
                 (line.partition("\t") for line in found.splitlines()) if index.isdigit()}
    return configured + sorted((font for font in installed if font[0].suffix.lower() in {".ttf", ".ttc"}),
                               key=lambda font: ("noto" not in font[0].name.lower(), "bold" in font[0].name.lower(), font))


def _add_fallback_fonts(pdf, text: str) -> None:
    """Find a font for every character. A PDF with silently missing text is worse than an error."""
    def uncovered(characters, family):
        return {character for character in characters if ord(character) not in pdf.fonts[family].cmap}

    # Spaces, joiners and variation selectors have no visible glyph of their own.
    visible = {character for character in text if unicodedata.category(character)[0] not in "CZ"
               and not 0xFE00 <= ord(character) <= 0xFE0F}
    missing = uncovered(visible, "manuscript")
    families, unavailable = [], set()
    while missing:
        character = min(missing)
        for path, index in _candidate_fonts(character):
            family = f"fallback{len(families)}"
            try:
                pdf.add_font(family, fname=str(path), collection_font_number=index)
            except Exception:  # Fonts vary widely. Skip any file that fpdf2 cannot read.
                pdf.fonts.pop(family, None)
                continue
            if character in uncovered(missing, family):
                pdf.fonts.pop(family)
                continue
            families.append(family)
            missing = uncovered(missing, family)
            break
        else:
            unavailable.add(character)
            missing.discard(character)
    if unavailable:
        sample = " ".join(sorted(unavailable)[:10])
        raise RuntimeError(f"No installed font contains these characters: {sample}. Install a font that covers them "
                           "or set NOVEL_PDF_FALLBACK_FONTS. DOCX and EPUB exports are not affected.")
    pdf.set_fallback_fonts(families, exact_match=False)


def _pdf(title: str, chapters: list[dict]) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos
    font = Path(os.environ.get("NOVEL_PDF_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    if not font.is_file():
        raise RuntimeError("Set NOVEL_PDF_FONT to a Unicode TrueType font.")
    pdf = FPDF()
    pdf.set_title(title)
    pdf.add_font("Manuscript", fname=str(font))
    _add_fallback_fonts(pdf, title + "⁂·" + "".join(
        text for heading, scenes in _chapters(chapters) for text in (heading, *scenes)))
    # Scripts such as Devanagari and Arabic need shaping to join and reorder their letters.
    pdf.set_text_shaping(True)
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
    title = _FORBIDDEN.sub("", title)
    chapters = [{**chapter, "title": _FORBIDDEN.sub("", chapter["title"]),
                 "scenes": [{**scene, "prose": _FORBIDDEN.sub("", scene["prose"])} for scene in chapter["scenes"]]}
                for chapter in chapters]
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
