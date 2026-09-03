"""
ingestion/loaders.py
----------------------
Per-format text extraction. Each loader returns a list of
(text, metadata) pairs so page/section provenance survives chunking --
Section 10 explicitly requires not discarding page/chapter information.
"""
from __future__ import annotations
from pathlib import Path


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
    doc = docx.Document(str(path))
    out = []
    for i, para in enumerate(doc.paragraphs):
        if para.text.strip():
            out.append((para.text, {"paragraph": i}))
    return out


def load_text(path: Path) -> list[tuple[str, dict]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    return [(text, {})]


LOADERS = {
    ".pdf": load_pdf,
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
