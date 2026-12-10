"""
ingestion/loaders.py
----------------------
Per-format text extraction. Each loader returns a list of
(text, metadata) pairs so page/section provenance survives chunking --
Section 10 explicitly requires not discarding page/chapter information.
"""
from __future__ import annotations
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree
import posixpath


def load_pdf(path: Path) -> list[tuple[str, dict]]:
    import pypdf
    reader = pypdf.PdfReader(str(path))
    out = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            out.append((text, {"page": i}))
    return out


def load_docx(path: Path) -> list[tuple[str, dict]]:
    import docx
    with ZipFile(path) as archive:
        _validate_archive(archive)
    doc = docx.Document(str(path))
    out = []
    for i, para in enumerate(doc.paragraphs):
        if para.text.strip():
            out.append((para.text, {"paragraph": i}))
    return out


def load_text(path: Path) -> list[tuple[str, dict]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    return [(text, {})]


def _validate_archive(archive: ZipFile) -> None:
    members = archive.infolist()
    if len(members) > 2000 or sum(member.file_size for member in members) > 40 * 1024**2:
        raise ValueError("Document archive is too large after decompression.")


def load_epub(path: Path) -> list[tuple[str, dict]]:
    container_ns = "{urn:oasis:names:tc:opendocument:xmlns:container}"
    package_ns = "{http://www.idpf.org/2007/opf}"
    with ZipFile(path) as archive:
        _validate_archive(archive)
        if archive.read("mimetype") != b"application/epub+zip":
            raise ValueError("Invalid EPUB package.")
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
        package_path = container.find(f".//{container_ns}rootfile").attrib["full-path"]
        package = ElementTree.fromstring(archive.read(package_path))
        manifest = {item.attrib["id"]: item.attrib["href"]
                    for item in package.findall(f".//{package_ns}item")}
        sections = []
        for item in package.findall(f".//{package_ns}itemref"):
            href = manifest[item.attrib["idref"]].split("#", 1)[0]
            member = posixpath.normpath(posixpath.join(posixpath.dirname(package_path), href))
            document = ElementTree.fromstring(archive.read(member))
            body = document.find("{http://www.w3.org/1999/xhtml}body")
            if body is not None:
                sections.append((" ".join(body.itertext()), {"section": href}))
        return sections


LOADERS = {
    ".pdf": load_pdf,
    ".epub": load_epub,
    ".docx": load_docx,
    ".txt": load_text,
    ".md": load_text,
}


def load_file(path: str | Path) -> list[tuple[str, dict]]:
    path = Path(path)
    loader = LOADERS.get(path.suffix.lower())
    if loader is None:
        raise ValueError(f"Unsupported file type: {path.suffix}")
    return loader(path)
